# Word / PowerPoint -> PDF, invisible and read-only. Args: source, target.pdf, file that receives our Office PID.
param([string]$Source, [string]$Pdf, [string]$PidFile)
$ErrorActionPreference = 'Stop'
$word = [IO.Path]::GetExtension($Source) -eq '.docx'
$name = if ($word) { 'WINWORD' } else { 'POWERPNT' }
$before = @(Get-Process $name -ErrorAction SilentlyContinue | ForEach-Object Id)
$app = New-Object -ComObject $(if ($word) { 'Word.Application' } else { 'PowerPoint.Application' })
$new = @(Get-Process $name | ForEach-Object Id | Where-Object { $before -notcontains $_ })
# PowerPoint is single-instance: if it was already open, it is the user's and stays open
$mine = $new.Count -eq 1
if ($mine) { Set-Content -LiteralPath $PidFile -Value $new[0] }
$security = $app.AutomationSecurity
try {
    $app.AutomationSecurity = 3   # macros off
    if ($word) {
        $app.DisplayAlerts = 0
        # ReadOnly, not in recent files; the dummy password makes a protected file fail instead of prompting
        $doc = $app.Documents.Open($Source, $false, $true, $false, 'x')
        try { $doc.ExportAsFixedFormat($Pdf, 17) } finally { $doc.Close($false) }
    } else {
        $doc = $app.Presentations.Open($Source, -1, 0, 0)   # ReadOnly, not Untitled, no window
        try { $doc.SaveAs($Pdf, 32) } finally { $doc.Close() }
    }
} finally {
    $app.AutomationSecurity = $security
    $open = if ($word) { $app.Documents.Count } else { $app.Presentations.Count }
    if ($mine -and $open -eq 0) { $app.Quit() }
    elseif ($mine -and $word) { $app.Visible = $true }   # the user opened a file into our instance: keep it
    [void][Runtime.InteropServices.Marshal]::ReleaseComObject($app)
}
