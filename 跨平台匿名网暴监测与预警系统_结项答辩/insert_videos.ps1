# Insert recorded demo videos into slides 10 and 12 of the defense deck.
# Put demo_video_01.mp4 and demo_video_02.mp4 next to this script, then run:
#   powershell -ExecutionPolicy Bypass -File insert_videos.ps1
$ErrorActionPreference = "Stop"
$dir = Split-Path -Parent $MyInvocation.MyCommand.Path
$pptx = Get-ChildItem -Path $dir -Filter *.pptx | Select-Object -First 1
if (-not $pptx) { Write-Host "No .pptx found"; exit 1 }
$v1 = Join-Path $dir "demo_video_01.mp4"
$v2 = Join-Path $dir "demo_video_02.mp4"
if (-not (Test-Path $v1)) { Write-Host "Missing demo_video_01.mp4"; exit 1 }
if (-not (Test-Path $v2)) { Write-Host "Missing demo_video_02.mp4"; exit 1 }

$ppt = New-Object -ComObject PowerPoint.Application
$pres = $ppt.Presentations.Open($pptx.FullName, $false, $false, $false)
$scale = $pres.PageSetup.SlideWidth / 1280.0
$left = 48 * $scale
$top = 127 * $scale
$w = 760 * $scale
$h = 428 * $scale

function Put-Video($slideIndex, $file) {
    $slide = $pres.Slides.Item($slideIndex)
    $shape = $slide.Shapes.AddMediaObject2($file, $false, $true, $left, $top, $w, $h)
    $shape.Left = $left
    $shape.Top = $top
    $shape.Width = $w
    $shape.Height = $h
    try { $shape.PlaySettings.PlayOnEntry = $true } catch {}
    Write-Host ("Inserted " + $file + " on slide " + $slideIndex)
}

Put-Video 10 $v1
Put-Video 12 $v2
$pres.Save()
$pres.Close()
$ppt.Quit()
Write-Host "Done. Videos embedded into the deck."
