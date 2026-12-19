# PraxisLint development

- Keep the Russian catalog and the English entry point in README aligned. Use docs/authoring.md and docs/profile.md for semantics. Review the operation, event window and sample independently. Keep catalog/ids.tsv and the migration map in sync.
- Edit catalog/rules.tsv and docs/template.html, then regenerate catalog.html with python3 praxislint.py build. Keep selector behavior equivalent in the browser and Python.
- Preserve IDs. Add a positive case and a counterexample when changing applicability. For incomplete evidence preserve uncertainty.
- Follow CONTRIBUTING.md for checks. Build the skill bundle from source and verify its references. Test the generated browser script with node tests/browser.cjs. Do not install skills or change another repository as a side effect of development.
- Use synthetic examples. Keep user annotations, credentials, private paths and real audit data out of the repository.
