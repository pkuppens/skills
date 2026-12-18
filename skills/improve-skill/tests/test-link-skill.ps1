#requires -Version 7
# Tests for link-skill.ps1 -Mode Check. Uses throwaway repositories under the temp directory;
# nothing in ~/.claude is touched. Run: pwsh skills/improve-skill/tests/test-link-skill.ps1
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false
$script = Join-Path $PSScriptRoot '../scripts/link-skill.ps1'
$root = Join-Path ([IO.Path]::GetTempPath()) "link-skill-test-$([guid]::NewGuid().ToString('N'))"
$mode = if ($IsWindows) { 'Junction' } else { 'Symlink' }
$failures = 0

function Invoke-TestGit([string]$dir) {
    git -C $dir -c user.name=test -c user.email=test@example.invalid -c commit.gpgsign=false -c core.hooksPath=/dev/null @args 2>&1 | Out-Null
    if ($LASTEXITCODE) { throw "git $args failed in $dir" }
}
function Publish-File([string]$dir, [string]$path, [string]$text) {
    New-Item -ItemType Directory -Force (Split-Path (Join-Path $dir $path)) | Out-Null
    Set-Content (Join-Path $dir $path) $text
    Invoke-TestGit $dir add -A
    Invoke-TestGit $dir commit -qm "change $path"
}
function Assert-Check([string]$label, [int]$code, [string]$pattern, [string]$repo = $dev, [string]$target = $targets, [string[]]$extra = @()) {
    $out = (pwsh -NoProfile -File $script @extra -Name demo -Repo $repo -Mode Check -TargetRoot $target -OverlayRoot (Join-Path $root 'overlays') 2>&1) -join "`n"
    if ($LASTEXITCODE -eq $code -and $out -match $pattern) { Write-Host "PASS $label" }
    else { Write-Host "FAIL $label (exit $LASTEXITCODE, expected $code and /$pattern/)`n$out"; $script:failures++ }
}
function New-Link([string]$repo, [string]$target, [string]$linkMode) {
    pwsh -NoProfile -File $script -Name demo -Repo $repo -Mode $linkMode -TargetRoot $target -OverlayRoot (Join-Path $root 'overlays') | Out-Null
    if ($LASTEXITCODE) { throw "linking ($linkMode) failed" }
}

try {
    New-Item -ItemType Directory $root | Out-Null
    $origin = Join-Path $root 'origin.git'; $dev = Join-Path $root 'dev'; $other = Join-Path $root 'other'
    $targets = Join-Path $root 'home/skills'; $overlayTargets = Join-Path $root 'home-overlay/skills'
    git init -q --bare -b main $origin
    git clone -q $origin $dev 2>$null
    Invoke-TestGit $dev checkout -q -B main
    Publish-File $dev 'skills/demo/SKILL.md' "---`nname: demo`ndescription: demo`n---`nv1"
    Publish-File $dev 'skills/unrelated/SKILL.md' 'v1'
    Invoke-TestGit $dev push -q -u origin main
    git -C $origin symbolic-ref HEAD refs/heads/main
    git clone -q $origin $other
    New-Link $dev $targets $mode

    Assert-Check 'in sync' 0 'OK:.*matches origin/main'

    Publish-File $other 'skills/unrelated/SKILL.md' 'v2'; Invoke-TestGit $other push -q
    Assert-Check 'another skill moved on origin' 0 'OK:'

    Publish-File $other 'skills/demo/SKILL.md' "---`nname: demo`ndescription: demo`n---`nv2"; Invoke-TestGit $other push -q
    Assert-Check 'merged upstream, not pulled' 0 'NOTE:.*origin/main.*1 behind.*pull'
    Assert-Check 'merged upstream, not pulled, strict' 1 'DRIFT:.*origin/main' $dev $targets @('-RequireOrigin')

    Invoke-TestGit $dev pull -q --ff-only
    Assert-Check 'merged and pulled' 0 'OK:'

    Invoke-TestGit $dev checkout -q -b feature/x
    Publish-File $dev 'skills/demo/SKILL.md' "---`nname: demo`ndescription: demo`n---`nunmerged"
    Assert-Check 'unmerged feature branch is live' 0 'NOTE:.*feature/x.*1 ahead'
    Assert-Check 'unmerged feature branch, strict' 1 'DRIFT:.*feature/x' $dev $targets @('-RequireOrigin')
    New-Link $dev $overlayTargets 'Overlay'
    Assert-Check 'overlay of an unmerged branch' 0 'NOTE:.*origin/main' $dev $overlayTargets
    Assert-Check 'overlay of an unmerged branch, strict' 1 'DRIFT:.*origin/main' $dev $overlayTargets @('-RequireOrigin')
    Invoke-TestGit $dev checkout -q main

    Add-Content (Join-Path $dev 'skills/demo/SKILL.md') 'local edit'
    Assert-Check 'uncommitted edit' 0 'NOTE:.*SKILL\.md'
    Invoke-TestGit $dev checkout -q -- .

    Set-Content (Join-Path $dev 'skills/demo/new.md') 'untracked'
    Assert-Check 'untracked file' 0 'NOTE:.*new\.md'
    Remove-Item (Join-Path $dev 'skills/demo/new.md')

    Invoke-TestGit $dev remote set-url origin (Join-Path $root 'gone.git')
    Assert-Check 'origin unreachable: compares with the last fetch' 0 'WARNING:.*fetch'

    $plain = Join-Path $root 'plain'
    New-Item -ItemType Directory (Join-Path $plain 'skills/demo') -Force | Out-Null
    Set-Content (Join-Path $plain 'skills/demo/SKILL.md') 'x'
    $plainTargets = Join-Path $root 'home-plain/skills'
    New-Link $plain $plainTargets $mode
    Assert-Check 'not a git checkout' 0 'NOTE:.*cannot compare' $plain $plainTargets
} finally {
    # Delete the links first so the recursive delete cannot follow one into a source.
    if (Test-Path $root) {
        Get-ChildItem $root -Directory -Recurse -Force -Attributes ReparsePoint | ForEach-Object { $_.Delete() }
        Remove-Item $root -Recurse -Force
    }
}
Write-Host "$failures failure(s)"
exit [int]($failures -gt 0)
