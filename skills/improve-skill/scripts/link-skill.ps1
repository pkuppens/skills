#requires -Version 7
<#
.SYNOPSIS  Link or overlay a canonical pkuppens/skills skill into ~/.claude/skills.
.PARAMETER Name         Skill folder name under <Repo>/skills.
.PARAMETER All          Instead of -Name: every skill in TargetRoot that is linked from a clone of <Repo> (same origin URL).
                        With Check: report each, exit 1 on any DRIFT. Otherwise: relink each to <Repo>; overlays stay
                        overlays. Other entries (plain copies, other repositories) are not touched. Fetches once.
.PARAMETER Repo         Path to the pkuppens/skills clone.
.PARAMETER Mode         Junction | Symlink | Overlay | Check. Check reports drift between the personal copy and
                        <Repo>, and prints a NOTE when <Repo>'s skill folder differs
                        from origin's default branch (a feature branch is a valid, explicit choice).
.PARAMETER RequireOrigin  With Check: treat a difference from origin's default branch as DRIFT (exit 1) instead of a NOTE.
.PARAMETER TargetRoot   Skills directory to write into (default ~/.claude/skills).
.PARAMETER OverlayRoot  Where <name>.yaml overlays live (default ~/.claude/skill-overlays).
#>
param(
    [string]$Name,
    [Parameter(Mandatory)][string]$Repo,
    [ValidateSet('Junction', 'Symlink', 'Overlay', 'Check')][string]$Mode = 'Junction',
    [switch]$RequireOrigin,
    [switch]$All,
    [switch]$NoFetch,   # internal: -All has already fetched
    [string]$TargetRoot = (Join-Path $HOME '.claude/skills'),
    [string]$OverlayRoot = (Join-Path $HOME '.claude/skill-overlays')
)
$ErrorActionPreference = 'Stop'
if ([bool]$Name -eq [bool]$All) { throw 'Give either -Name or -All' }

# Identifies the repository a folder belongs to, so clones of the same origin match across protocols.
function Get-RepoId([string]$dir) {
    $PSNativeCommandUseErrorActionPreference = $false
    $url = git -C $dir remote get-url origin 2>$null
    if ($url) { return $url.Trim() -replace '^\w+://([^@/]+@)?', '' -replace '^[^@/\\]+@([^:]+):', '$1/' -replace '(\.git)?[\\/]*$', '' }
    git -C $dir rev-parse --show-toplevel 2>$null
}

# A link counts when it points at <clone>/skills/<its name> of this repository. A broken link cannot be
# verified, so the path shape alone decides: it loads nothing as it is.
function Test-OwnLink($item, [string]$repoId) {
    if ($item.LinkType -notin 'Junction', 'SymbolicLink') { return $false }
    $raw = "$(@($item.Target)[0])"
    if ($raw -notmatch "[\\/]skills[\\/]$([regex]::Escape($item.Name))[\\/]?$") { return $false }
    if (-not (Test-Path -LiteralPath $raw)) { return $true }
    (Get-RepoId $raw) -eq $repoId
}

function Test-OwnOverlay($item, [string]$repoId) {
    if ($item.LinkType -or -not $item.PSIsContainer) { return $false }
    if (Test-Path (Join-Path $OverlayRoot "$($item.Name).yaml")) { return Test-Path (Join-Path $Repo "skills/$($item.Name)") }
    foreach ($c in Get-ChildItem $item.FullName -Directory -Force) {
        if ($c.LinkType -notin 'Junction', 'SymbolicLink') { continue }
        $raw = "$(@($c.Target)[0])"
        if ($raw -match "[\\/]skills[\\/]$([regex]::Escape($item.Name))[\\/]" -and (Test-Path -LiteralPath $raw) -and (Get-RepoId $raw) -eq $repoId) { return $true }
    }
    $false
}

if ($All) {
    if (-not (Test-Path (Join-Path $Repo 'skills'))) { throw "No skills folder in $Repo" }
    if (-not (Test-Path $TargetRoot)) { throw "$TargetRoot does not exist" }
    $repoId = Get-RepoId $Repo
    if (-not $repoId) { throw "$Repo is not a git checkout; -All cannot tell which links are its own" }
    if ($Mode -eq 'Check') {
        $PSNativeCommandUseErrorActionPreference = $false
        git -C $Repo fetch --quiet origin 2>$null
        if ($LASTEXITCODE) { Write-Warning 'git fetch failed; comparing with the last fetched state' }
    }
    $bad = 0; $count = 0
    foreach ($item in Get-ChildItem $TargetRoot -Force | Sort-Object Name) {
        $isOverlay = Test-OwnOverlay $item $repoId
        if (-not $isOverlay -and -not (Test-OwnLink $item $repoId)) { continue }
        $count++
        if (-not (Test-Path (Join-Path $Repo "skills/$($item.Name)/SKILL.md"))) {
            Write-Output "DRIFT: $($item.Name) is linked but $Repo has no such skill"; $bad = 1; continue
        }
        $m = if ($isOverlay -and $Mode -ne 'Check') { 'Overlay' } else { $Mode }
        try {
            & $PSCommandPath -Name $item.Name -Repo $Repo -Mode $m -RequireOrigin:$RequireOrigin -NoFetch -TargetRoot $TargetRoot -OverlayRoot $OverlayRoot
            if ($LASTEXITCODE -and $Mode -eq 'Check') { $bad = 1 }
        } catch { Write-Output "DRIFT: $($item.Name): $_"; $bad = 1 }
    }
    Write-Output "$count skill(s) linked from this repository"
    exit $bad
}
$src = Join-Path $Repo "skills/$Name"
$dst = Join-Path $TargetRoot $Name
$overlay = Join-Path $OverlayRoot "$Name.yaml"
if (-not (Test-Path (Join-Path $src 'SKILL.md'))) { throw "No SKILL.md in $src" }

function Get-Norm([string]$p) { (Get-Content -Raw $p) -replace "`r`n", "`n" }

function Build-OverlaySkillMd {
    $text = Get-Norm (Join-Path $src 'SKILL.md')
    $extra = if (Test-Path $overlay) { (Get-Norm $overlay).TrimEnd("`n") } else { '' }
    if (-not $text.StartsWith("---`n")) { throw 'SKILL.md has no frontmatter' }
    $end = $text.IndexOf("`n---`n", 4)
    if ($end -lt 0) { throw 'SKILL.md frontmatter not closed' }
    $head = $text.Substring(0, $end)
    $rest = $text.Substring($end)
    if ($extra) { $head = "$head`n$extra" }
    $head + $rest
}

function Resolve-LinkTarget($item) { try { (Resolve-Path -LiteralPath @($item.Target)[0] -ErrorAction Stop).Path } catch { $null } }

# The linked clone can be on any branch, so "matches <Repo>" does not mean "matches what is merged".
# Returns a note; an empty result means the skill folder equals origin's default branch.
function Get-OriginNote {
    $PSNativeCommandUseErrorActionPreference = $false
    if (-not $NoFetch) {
        git -C $src fetch --quiet origin 2>$null
        if ($LASTEXITCODE) { Write-Warning 'git fetch failed; comparing with the last fetched state' }
    }
    $ref = git -C $src symbolic-ref --quiet --short refs/remotes/origin/HEAD 2>$null
    if (-not $ref) { $ref = 'origin/main' }
    git -C $src rev-parse --quiet --verify "$ref^{commit}" 2>$null | Out-Null
    if ($LASTEXITCODE) { return "cannot compare skills/$Name with $ref (not a git checkout, or no such ref)" }
    $files = @(git -C $src diff --name-only --relative $ref -- .) + @(git -C $src ls-files --others --exclude-standard -- .)
    if ($files) {
        $branch = git -C $src branch --show-current
        if (-not $branch) { $branch = 'detached HEAD' }
        $ab = (git -C $src rev-list --left-right --count "HEAD...$ref" -- . 2>$null) -split '\s+'
        $dir = if ($ab.Count -eq 2) { "; $($ab[1]) behind, $($ab[0]) ahead: " + $(if ($ab[1] -ne '0') { 'git pull --ff-only' } else { 'push or merge' }) } else { '' }
        "skills/$Name differs from $ref (checkout: $branch$dir): $($files -join ', ')"
    }
    $script:comparedRef = $ref
}

if ($Mode -eq 'Check') {
    if (-not (Test-Path $dst)) { Write-Output "DRIFT: $dst does not exist"; exit 1 }
    $item = Get-Item $dst -Force
    if ($item.LinkType -in 'Junction', 'SymbolicLink') {
        $target = Resolve-LinkTarget $item
        if ($target -ne (Resolve-Path $src).Path) {
            Write-Output "DRIFT: $dst points at $(if ($target) { $target } else { 'a missing target' }), not $src"; exit 1
        }
        $note = Get-OriginNote
        if ($note -and $RequireOrigin) { Write-Output "DRIFT: $note"; exit 1 }
        if ($note) { Write-Output "NOTE: $note" }
        Write-Output "OK: $dst -> $src ($($item.LinkType))$(if (-not $note) { ", matches $comparedRef" })"; exit 0
    }
    $bad = 0
    if ((Get-Norm (Join-Path $dst 'SKILL.md')) -ne (Build-OverlaySkillMd)) { Write-Output 'DRIFT: SKILL.md differs from canonical+overlay'; $bad = 1 }
    foreach ($d in Get-ChildItem $src -Directory) {
        $t = Join-Path $dst $d.Name
        if (-not (Test-Path $t)) { Write-Output "DRIFT: missing $($d.Name)"; $bad = 1; continue }
        $ti = Get-Item $t -Force
        if ($ti.LinkType -in 'Junction', 'SymbolicLink') {
            if ((Resolve-LinkTarget $ti) -ne $d.FullName) { Write-Output "DRIFT: $($d.Name) links elsewhere"; $bad = 1 }
        } else { Write-Output "DRIFT: $($d.Name) is a plain copy, not a link"; $bad = 1 }
    }
    foreach ($f in Get-ChildItem $src -File | Where-Object Name -ne 'SKILL.md') {
        $t = Join-Path $dst $f.Name
        if (-not (Test-Path $t) -or (Get-Norm $t) -ne (Get-Norm $f.FullName)) { Write-Output "DRIFT: $($f.Name) missing or different"; $bad = 1 }
    }
    foreach ($e in Get-ChildItem $dst -Force) {
        if ($e.Name -ne 'SKILL.md' -and -not (Test-Path (Join-Path $src $e.Name))) { Write-Output "DRIFT: stale extra entry $($e.Name)"; $bad = 1 }
    }
    $note = Get-OriginNote
    if ($note -and $RequireOrigin) { Write-Output "DRIFT: $note"; $bad = 1 }
    elseif ($note) { Write-Output "NOTE: $note" }
    if (-not $bad) { Write-Output "OK: $dst (overlay) matches canonical$(if (-not $note) { " and $comparedRef" })" }
    exit $bad
}

New-Item -ItemType Directory -Force $TargetRoot | Out-Null
$srcFull = (Resolve-Path $src).Path
$new = "$dst.new"
if (Test-Path $new) { throw "$new exists from an interrupted run; inspect and remove it" }

# Build the replacement beside the old copy first, so a failure (no Developer Mode for
# symlinks, hard link across volumes) leaves the existing skill untouched.
try {
    switch ($Mode) {
        'Junction' { New-Item -ItemType Junction -Path $new -Target $srcFull | Out-Null }
        'Symlink' { New-Item -ItemType SymbolicLink -Path $new -Target $srcFull | Out-Null }
        'Overlay' {
            New-Item -ItemType Directory $new | Out-Null
            foreach ($d in Get-ChildItem $src -Directory) {
                New-Item -ItemType Junction -Path (Join-Path $new $d.Name) -Target $d.FullName | Out-Null
            }
            foreach ($f in Get-ChildItem $src -File | Where-Object Name -ne 'SKILL.md') {
                New-Item -ItemType HardLink -Path (Join-Path $new $f.Name) -Target $f.FullName | Out-Null
            }
            $skillMd = Join-Path (Resolve-Path $new).Path 'SKILL.md'
            [IO.File]::WriteAllText($skillMd, (Build-OverlaySkillMd))
        }
    }
} catch {
    if (Test-Path $new) { (Get-Item $new -Force).Delete() 2>$null; if (Test-Path $new) { Remove-Item $new -Recurse -Force } }
    throw
}

if (Test-Path $dst) {
    $it = Get-Item $dst -Force
    if ($it.LinkType -in 'Junction', 'SymbolicLink') { $it.Delete() }   # removes the link only, never the target contents
    else {
        # Backups live outside skills/ so Claude Code does not load them as a second skill.
        $bk = Join-Path (Split-Path $TargetRoot) 'skill-backups'
        New-Item -ItemType Directory -Force $bk | Out-Null
        Move-Item $dst (Join-Path $bk "$Name.$(Get-Date -Format yyyyMMddHHmmss)")
    }
}
Move-Item $new $dst
Write-Output "Linked ($Mode): $dst <- $src"
