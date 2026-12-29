param([string]$Out)
# Word: builds the Khmer documents and exports them and the .docx to PDF. PowerPoint: exports the .pptx. No windows.
$ErrorActionPreference = 'Stop'
$jobs = Get-Content -Raw -Encoding UTF8 "$Out\build\office.json" | ConvertFrom-Json
$word = New-Object -ComObject Word.Application
try {
  $word.Visible = $false; $word.DisplayAlerts = 0
  foreach ($job in $jobs) {
    $doc = $word.Documents.Add()
    foreach ($b in $job.blocks) {
      $r = $doc.Content; $r.Collapse(0)
      if ($b.table) {
        $rows = $b.table.Count; $cols = $b.table[0].Count
        $t = $doc.Tables.Add($r, $rows, $cols); $t.Borders.Enable = 1
        for ($i = 0; $i -lt $rows; $i++) { for ($j = 0; $j -lt $cols; $j++) { $t.Cell($i + 1, $j + 1).Range.Text = [string]$b.table[$i][$j] } }
      } elseif ($b.break) { $r.InsertBreak(7) }
      else {
        $text = if ($b.h) { $b.h } else { $b.p }
        $r.InsertAfter([string]$text); $r.InsertParagraphAfter()
      }
    }
    $f = $doc.Content.Font
    $f.Name = $job.font; $f.NameBi = $job.font; $f.Size = $job.size; $f.SizeBi = $job.size
    $doc.Content.ParagraphFormat.SpaceAfter = 8
    foreach ($t in $doc.Tables) { $t.Range.Font.Size = 9.5; $t.Range.Font.SizeBi = 9.5; $t.Range.ParagraphFormat.SpaceAfter = 0 }
    $pages = $doc.ComputeStatistics(2)
    if ($pages -ne $job.pages) { Write-Output "WARNING $($job.id): $pages pages, planned $($job.pages)" }
    $doc.ExportAsFixedFormat("$Out\docs\$($job.id).pdf", 17)
    $doc.Close(0)
  }
  $doc = $word.Documents.Open("$Out\docs\handbook-update.docx", $false, $true)
  $doc.ExportAsFixedFormat("$Out\build\handbook-update.pdf", 17)
  $doc.Close(0)
} finally { $word.Quit([ref]0) }
$ppt = New-Object -ComObject PowerPoint.Application
$wasOpen = $ppt.Presentations.Count
try {
  $p = $ppt.Presentations.Open("$Out\docs\harvest-briefing.pptx", -1, 0, 0)  # read only, no window
  $p.SaveAs("$Out\build\harvest-briefing.pdf", 32)
  $p.Close()
} finally { if ($wasOpen -eq 0) { $ppt.Quit() } }
