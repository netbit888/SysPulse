# Read-only system snapshot collector for Windows 11 / PowerShell 5.1+
# Uses WMI/CIM performance counters only; never modifies system state.
$ErrorActionPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

function Num($v, $default = 0) {
    if ($null -eq $v) { return $default }
    try { return [double]$v } catch { return $default }
}

$os = Get-CimInstance Win32_OperatingSystem
$cpuInfo = @(Get-CimInstance Win32_Processor)[0]
$gpuInfo = @(Get-CimInstance Win32_VideoController)
$physDisks = @(Get-PhysicalDisk -ErrorAction SilentlyContinue)
$diskDrives = @(Get-CimInstance Win32_DiskDrive -ErrorAction SilentlyContinue)
$power = powercfg /getactivescheme
$boot = $os.LastBootUpTime
$uptimeSec = [math]::Max(0, ((Get-Date) - $boot).TotalSeconds)

$totalMB = [math]::Round((Num $os.TotalVisibleMemorySize) / 1024, 1)
$freeMB = [math]::Round((Num $os.FreePhysicalMemory) / 1024, 1)
$usedMB = [math]::Round($totalMB - $freeMB, 1)
$memPerf = Get-CimInstance Win32_PerfFormattedData_PerfOS_Memory

# CPU total and per-logical-core
$cpuRows = @(Get-CimInstance Win32_PerfFormattedData_PerfOS_Processor)
$cpuTotal = Num ($cpuRows | Where-Object { $_.Name -eq '_Total' } | Select-Object -First 1).PercentProcessorTime
$cores = @($cpuRows | Where-Object { $_.Name -match '^\d+$' } | Sort-Object { [int]$_.Name } | ForEach-Object {
    [ordered]@{ id = [int]$_.Name; pct = [math]::Round((Num $_.PercentProcessorTime), 1) }
})
$coreCount = [math]::Max(1, $cores.Count)

# Disks
$diskPerf = @(Get-CimInstance Win32_PerfFormattedData_PerfDisk_PhysicalDisk | Where-Object { $_.Name -ne '_Total' })
$diskList = foreach ($d in $diskPerf) {
    $phys = if ($physDisks.Count -gt 0) { $physDisks[0] } else { $null }
    $drive = if ($diskDrives.Count -gt 0) { $diskDrives[0] } else { $null }
    $sizeBytes = 0
    if ($phys -and $phys.Size) { $sizeBytes = $phys.Size }
    elseif ($drive -and $drive.Size) { $sizeBytes = $drive.Size }
    [ordered]@{
        name = $d.Name
        mediaType = if ($phys -and $phys.MediaType) { [string]$phys.MediaType } else { 'SSD' }
        health = if ($phys -and $phys.HealthStatus) { [string]$phys.HealthStatus } else { 'Unknown' }
        sizeGB = [math]::Round((Num $sizeBytes) / 1GB, 1)
        activePct = [math]::Round((Num $d.PercentDiskTime), 1)
        readMBps = [math]::Round((Num $d.DiskReadBytesPersec) / 1MB, 2)
        writeMBps = [math]::Round((Num $d.DiskWriteBytesPersec) / 1MB, 2)
        queue = [math]::Round((Num $d.CurrentDiskQueueLength), 2)
        latMs = [math]::Round((Num $d.AvgDisksecPerTransfer) * 1000, 2)
    }
}

# Network
$netPerf = @(Get-CimInstance Win32_PerfFormattedData_Tcpip_NetworkInterface | Where-Object { $_.Name -notmatch 'Loopback|Terado|WAN Miniport' })
$netList = foreach ($n in $netPerf) {
    [ordered]@{
        name = $n.Name
        rxMBps = [math]::Round((Num $n.BytesReceivedPersec) / 1MB, 2)
        txMBps = [math]::Round((Num $n.BytesSentPersec) / 1MB, 2)
        bandwidthMBps = [math]::Round((Num $n.CurrentBandwidth) / 8MB, 1)
    }
}

# GPU engines by type and by PID
$gpuRows = @(Get-CimInstance Win32_PerfFormattedData_GPUPerformanceCounters_GPUEngine)
$gpuByType = @{}
$gpuByPid = @{}
foreach ($g in $gpuRows) {
    $pct = Num $g.UtilizationPercentage
    $nm = [string]$g.Name
    if ($nm -match 'engtype_([A-Za-z0-9]+)') { $et = $Matches[1] } else { $et = 'Other' }
    if (-not $gpuByType.ContainsKey($et)) { $gpuByType[$et] = 0.0 }
    $gpuByType[$et] += $pct
    if ($nm -match '^pid_(\d+)_') {
        $pidVal = [int]$Matches[1]
        if (-not $gpuByPid.ContainsKey($pidVal)) {
            $gpuByPid[$pidVal] = [ordered]@{ pid = $pidVal; pct = 0.0; engines = @{} }
        }
        $gpuByPid[$pidVal].pct += $pct
        if (-not $gpuByPid[$pidVal].engines.ContainsKey($et)) { $gpuByPid[$pidVal].engines[$et] = 0.0 }
        $gpuByPid[$pidVal].engines[$et] += $pct
    }
}
$gpu3D = [math]::Round((Num $gpuByType['3D']), 1)
$gpuTotal = [math]::Round(($gpuByType.Values | Measure-Object -Sum).Sum, 1)

# Processes
$procRows = @(Get-CimInstance Win32_PerfFormattedData_PerfProc_Process | Where-Object { $_.Name -ne '_Total' -and $_.Name -ne 'Idle' })
$procMap = @{}
foreach ($p in $procRows) {
    $pidVal = [int](Num $p.IDProcess)
    $name = [string]$p.Name
    if ($name -eq '') { continue }
    $wsMB = [math]::Round((Num $p.WorkingSet) / 1MB, 1)
    $cpuPct = [math]::Round((Num $p.PercentProcessorTime) / $coreCount, 2)
    $gpuPct = 0
    if ($gpuByPid.ContainsKey($pidVal)) { $gpuPct = [math]::Round($gpuByPid[$pidVal].pct, 1) }
    $procMap[$pidVal] = [ordered]@{
        pid = $pidVal
        name = $name
        cpu = $cpuPct
        memMB = $wsMB
        gpu = $gpuPct
        ioMBps = [math]::Round((Num $p.IODataBytesPersec) / 1MB, 2)
        threads = [int](Num $p.ThreadCount)
        handles = [int](Num $p.HandleCount)
    }
}
$procs = @($procMap.Values | Sort-Object cpu -Descending | Select-Object -First 40)

# Startup items
$startup = @(Get-CimInstance Win32_StartupCommand | ForEach-Object {
    [ordered]@{ name = [string]$_.Name; command = [string]$_.Command; location = [string]$_.Location }
})

# Services
$svcAll = @(Get-CimInstance Win32_Service)
$svcRunning = @($svcAll | Where-Object { $_.State -eq 'Running' })
$svcAutoRunning = @($svcAll | Where-Object { $_.State -eq 'Running' -and $_.StartMode -eq 'Auto' })
$svcThirdParty = @($svcRunning | Where-Object {
    $_.PathName -and $_.PathName -notmatch 'C:\\Windows\\system32|C:\\Windows\\SysWOW64|\\DriverStore\\'
} | Select-Object -First 20 | ForEach-Object {
    [ordered]@{ name = [string]$_.DisplayName; service = [string]$_.Name; startMode = [string]$_.StartMode }
})

$snapshot = [ordered]@{
    ts = (Get-Date).ToString('yyyy-MM-dd HH:mm:ss')
    os = [string]$os.Caption
    version = [string]$os.Version
    arch = [string]$os.OSArchitecture
    cpuName = [string]$cpuInfo.Name
    cpuCores = [int](Num $cpuInfo.NumberOfCores)
    cpuThreads = [int](Num $cpuInfo.NumberOfLogicalProcessors)
    gpuName = (@($gpuInfo | ForEach-Object { [string]$_.Name }) -join ' / ')
    gpuDriver = (@($gpuInfo | ForEach-Object { [string]$_.DriverVersion }) -join ' / ')
    resolution = '0x0'
    powerPlan = 'Unknown'
    uptimeSec = [int]$uptimeSec
    cpu = [ordered]@{ total = [math]::Round($cpuTotal, 1); cores = $cores }
    memory = [ordered]@{
        totalMB = $totalMB
        usedMB = $usedMB
        freeMB = $freeMB
        usedPct = [math]::Round(($usedMB / [math]::Max(1, $totalMB)) * 100, 1)
        commitPct = [math]::Round((Num $memPerf.PercentCommittedBytesInUse), 1)
        commitMB = [math]::Round((Num $memPerf.CommittedBytes) / 1MB, 1)
        pageReads = [int](Num $memPerf.PagesReadPersec)
        pageWrites = [int]((Num $memPerf.PagesInputPersec) + (Num $memPerf.PagesOutputPersec))
    }
    disks = @($diskList)
    network = @($netList)
    gpu = [ordered]@{
        total3D = $gpu3D
        totalAll = $gpuTotal
        engines = $gpuByType
        topProcs = @($gpuByPid.Values | Sort-Object pct -Descending | Select-Object -First 8 | ForEach-Object {
            [ordered]@{ pid = $_.pid; pct = [math]::Round($_.pct, 1); engines = $_.engines }
        })
    }
    processes = $procs
    startup = $startup
    services = [ordered]@{
        total = $svcAll.Count
        running = $svcRunning.Count
        stopped = $svcAll.Count - $svcRunning.Count
        autoRun = $svcAutoRunning.Count
        thirdParty = @($svcThirdParty)
    }
}
if ($gpuInfo[0]) {
    $snapshot.resolution = "$($gpuInfo[0].CurrentHorizontalResolution)x$($gpuInfo[0].CurrentVerticalResolution)"
}
if ($power -match '\((.+)\)') { $snapshot.powerPlan = $Matches[1] }

$json = $snapshot | ConvertTo-Json -Depth 8 -Compress
Write-Output $json
