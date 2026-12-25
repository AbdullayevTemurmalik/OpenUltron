# Language packs

One small JSON file per language. The words that decide what Ultron does (yes, no,
remember, forget, remind) and the voice it speaks with live here, not in the code.

**A language is added only after a person who speaks it has checked every phrase.**
A wrong "yes" phrase could approve an action the user did not want. Say who checked
the pack in `checked_by`.

Fields: `code`, `name`, `script` (a regex for the language's own letters, or empty),
`tts_voice`, `yes`, `yes_and`, `no`, `remember`, `forget`, `remind` (regular-expression
fragments joined with `|`), `latin_words` (words of the language written in Latin
letters, used to pick the voice) and `checked_by`.

English comes first, then the other packs in alphabetical order. Phrases never need to
be escaped for the `\b` boundaries around them.
