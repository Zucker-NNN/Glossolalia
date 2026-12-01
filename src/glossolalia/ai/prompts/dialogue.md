Write a ${TURNS}-turn dialogue in ${TARGET_LANG} between ${ROLES} about: ${SCENE}.
Use these words naturally: ${WORDS}
Level: ${DIFFICULTY}.

Each turn must contain speaker, "en" (the ${TARGET_LANG} line; key name is fixed) and "zh" (the ${NATIVE_LANG} translation; key name is fixed).

Reply with JSON only:
{"scene": "scene", "turns": [{"speaker": "A", "en": "line in ${TARGET_LANG}", "zh": "translation in ${NATIVE_LANG}"}]}
