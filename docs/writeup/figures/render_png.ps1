# Render the Writeup SVGs to PNG with headless Microsoft Edge (ships with Windows 11).
# Usage (from anywhere):  pwsh docs/writeup/figures/render_png.ps1
$edge = "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
$dir = $PSScriptRoot
$prof = Join-Path ([System.IO.Path]::GetTempPath()) "ple-figures-edge"
$sizes = [ordered]@{
  "architecture" = "1200,860"; "score_vs_compute" = "1200,760"; "failure_breakdown" = "1200,760"
  "cross_model" = "1200,760"; "cover" = "1600,900"
}
foreach ($n in $sizes.Keys) {
  $url = "file:///" + ((Join-Path $dir "$n.svg") -replace '\\', '/')
  $args = @("--headless=new", "--disable-gpu", "--hide-scrollbars", "--user-data-dir=`"$prof`"",
            "--window-size=$($sizes[$n])", "--screenshot=`"$(Join-Path $dir "$n.png")`"", $url)
  $p = Start-Process -FilePath $edge -ArgumentList $args -Wait -PassThru -NoNewWindow
  "$n exit $($p.ExitCode)"
}
