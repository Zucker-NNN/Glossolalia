Write ${COUNT} example sentence(s) in ${TARGET_LANG} for this word: ${WORDS}
Level: ${DIFFICULTY}. Scenes: ${SCENES}.

Each sentence object must contain "en" (the ${TARGET_LANG} sentence; key name is fixed) and "zh" (the ${NATIVE_LANG} translation; key name is fixed). Do not repeat.

Reply with JSON only:
{"sentences": [{"en": "sentence in ${TARGET_LANG}", "zh": "translation in ${NATIVE_LANG}"}]}
