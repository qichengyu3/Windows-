$ErrorActionPreference = 'Stop'

$themeName = 'mac-hover'
$dest = Join-Path $env:APPDATA "com.seelen.seelen-ui\themes\$themeName"
$src = Join-Path $PSScriptRoot 'theme'

if (-not (Test-Path $src)) {
    throw "找不到 theme 目录：$src"
}

if (Test-Path $dest) {
    Remove-Item -LiteralPath $dest -Recurse -Force
}
New-Item -ItemType Directory -Path (Split-Path $dest) -Force | Out-Null
Copy-Item -LiteralPath $src -Destination $dest -Recurse

Write-Host "主题已复制到：$dest"

$candidates = @(
    'C:\Program Files\Seelen\Seelen UI\slu.exe',
    "$env:LOCALAPPDATA\Programs\Seelen UI\slu.exe"
)
$slu = $candidates | Where-Object { Test-Path $_ } | Select-Object -First 1

if ($slu) {
    & $slu resource load theme (Join-Path $dest 'metadata.yml')
    Write-Host "已通过 slu.exe 加载主题。"
    Write-Host "如果没生效，执行：& `"$slu`" restart"
} else {
    Write-Warning "没找到 slu.exe，请手动在 Seelen 设置 → 主题 中启用。"
}

Write-Host ""
Write-Host "下一步：Win + K 打开 Seelen 设置 → 主题 → 启用 “macOS 悬停放大”。"
Write-Host "推荐同时把 Dock 的 hideMode 设为 Never（参考 settings.example.json）。"
