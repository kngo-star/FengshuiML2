# MoGe-2 (übernommener Code)

Quelle: https://github.com/microsoft/MoGe, Commit 7ff472d (14.12.2026), nur der Teil zum Auswerten eines Fotos.
Wang u. a., „MoGe-2: Accurate Monocular Geometry with Metric Scale and Sharp Details“, 2025.

- **Code:** MIT (Microsoft), DINOv2-Teile Apache 2.0 (Meta) – Text in `LICENSE`.
- **Modellgewichte** (`microsoft/moge-2-vitb-normal`, 419 MB, lädt die App beim ersten Foto): **CC BY-NC-SA 4.0, nur für
  nicht kommerzielle Nutzung.** Wird die App verkauft oder verdient sie Geld: `FENGSHUI_TIEFE=da2` setzen.

Geändert: Abhängigkeit `utils3d` entfernt, Trainingscode und Punktkarten-Neuberechnung weggelassen, Verkleinern auf
Apple-Chips über die CPU.
