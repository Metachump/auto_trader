# The Saturday review (Prompt 13). Run by the Windows scheduled task "Reviews", every Saturday at 9:00 am.
# With Claude Code installed (claude on PATH) it runs the review skill; otherwise only the fixed steps
# (python -m src.review), which still write the reports, send Telegram and rebuild section 13.
$ErrorActionPreference = "Continue"
$repo = Split-Path -Parent $PSScriptRoot
Set-Location $repo
$log = Join-Path $repo "logs\review_task.log"
"==== $(Get-Date -Format s) review ====" | Out-File -FilePath $log -Append -Encoding utf8
$claude = Get-Command claude -ErrorAction SilentlyContinue
if ($claude) {
    & claude -p "Use the review skill in .claude/skills/review/SKILL.md: do the parts that are due, then tell me what you wrote." `
        --permission-mode acceptEdits 2>&1 | Out-File -FilePath $log -Append -Encoding utf8
} else {
    "claude not found on PATH: running the fixed steps only" | Out-File -FilePath $log -Append -Encoding utf8
    & "$repo\.venv\Scripts\python.exe" -m src.review 2>&1 | Out-File -FilePath $log -Append -Encoding utf8
}
"==== exit $LASTEXITCODE ====" | Out-File -FilePath $log -Append -Encoding utf8
