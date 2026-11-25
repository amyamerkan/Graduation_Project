# Refresh TOC / list of figures / SEQ fields with Microsoft Word, then export PDF.
param(
  [string]$Docx = "$PSScriptRoot\output\docx\Bao_cao_Do_an_Tot_nghiep_Tri_Viet_2026_mau_TDTU.docx",
  [string]$Pdf = "$PSScriptRoot\output\pdf\Bao_cao_Do_an_Tot_nghiep_Tri_Viet_2026_mau_TDTU.pdf"
)
$word = New-Object -ComObject Word.Application
$word.Visible = $false
$word.DisplayAlerts = 0
try {
  $doc = $word.Documents.Open((Resolve-Path $Docx).Path)
  $doc.Fields.Update() | Out-Null
  foreach ($toc in $doc.TablesOfContents) { $toc.Update() }
  foreach ($tof in $doc.TablesOfFigures) { $tof.Update() }
  $doc.Repaginate()
  foreach ($toc in $doc.TablesOfContents) { $toc.UpdatePageNumbers() }
  foreach ($tof in $doc.TablesOfFigures) { $tof.UpdatePageNumbers() }
  $doc.Save()
  New-Item -ItemType Directory -Force (Split-Path $Pdf) | Out-Null
  $doc.ExportAsFixedFormat($Pdf, 17)  # 17 = wdExportFormatPDF
  "pages: " + $doc.ComputeStatistics(2)
  "toc: " + $doc.TablesOfContents.Count + ", figures/tables lists: " + $doc.TablesOfFigures.Count
  foreach ($tof in $doc.TablesOfFigures) { "list entries: " + $tof.Range.Paragraphs.Count }
  $doc.Close()
} finally {
  $word.Quit()
}
