# TitikRupa 2.4 — Implementation Notes

## Review focus
When a user clicks a finding's `Lihat T#/V#` action, the finding card is marked, the target element is selected, and the canvas is automatically zoomed and centered. A persistent emerald focus box is surrounded by a pulsing amber halo, sparkle markers, and an `AREA YANG DITINJAU` label. The pulse runs a few cycles so the user can locate the target without an indefinitely distracting animation.

## Context-aware recommendations
Recommendations are derived from the current audit findings. Only matching tools are shown in the primary recommendation area. If no tool maps safely to a finding, the UI explicitly says that no automatic filter should be forced and suggests manual editing. All seven tools remain accessible in a collapsed “Jelajahi semua alat visual” section and in the bottom tool dock.

## Interactive onboarding
The existing quick-start modal remains available. A new “Tur interaktif” action opens a spotlight tour. The surrounding interface is darkened while the current target is highlighted. The tour adapts to the current state: before upload it introduces file upload and target media; after analysis it covers the canvas, findings, jump-to-area action, contextual suggestions, visual tools, and export.

## Product language
Visible labels no longer frame the application as a class assignment. “Bab” is replaced with “CV” identifiers; “7 Bab CV” becomes “Alat Visual”; and the landing coverage heading becomes “Teknologi Visual di Balik Analisis”. The underlying reference chapters and algorithm catalog remain intact.
