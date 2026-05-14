# 注册 Windows 计划任务：每日 22:30 自动运行基金数据增量更新
$TaskName = "FundQuant_DailyUpdate"
$ScriptPath = "d:\CODE\Fund\fund-quant\scripts\incremental_update_nav.py"
$WorkingDir = "d:\CODE\Fund\fund-quant"
$PythonPath = (Get-Command python).Source

# 构建执行命令（将输出同时写入日志文件）
$LogFile = "$WorkingDir\logs\daily_update.log"
$Execute = "cmd /c `"`"$PythonPath`" `"$ScriptPath`" >> `"$LogFile`" 2>&1`""

# 如果任务已存在则删除
$existing = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if ($existing) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    Write-Host "已删除旧任务: $TaskName"
}

# 创建每日 22:30 触发的任务
$Action = New-ScheduledTaskAction -Execute "cmd" -Argument "/c `"$PythonPath`" `"$ScriptPath`" >> `"$LogFile`" 2>&1" -WorkingDirectory $WorkingDir
$Trigger = New-ScheduledTaskTrigger -Daily -At "22:30"
$Settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable

Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings -Description "基金量化项目：每日22:30自动增量更新基金净值与指数行情" | Out-Null

Write-Host "任务注册成功！"
Write-Host "任务名称: $TaskName"
Write-Host "执行时间: 每日 22:30"
Write-Host "执行命令: $Execute"
Write-Host "日志文件: $LogFile"
Write-Host ""
Write-Host "你可以通过以下命令手动测试："
Write-Host "  Start-ScheduledTask -TaskName $TaskName"
