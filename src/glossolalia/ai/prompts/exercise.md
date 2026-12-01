Write vocabulary exercises for ${TARGET_LANG}.

Words: ${WORDS}
Level: ${DIFFICULTY}. Count: ${COUNT}. Types: ${TYPES} (only choice, fill or spelling). Extra: ${EXTRA}.

Questions and options are in ${TARGET_LANG}; explanations are in ${NATIVE_LANG}.
The JSON keys keep their fixed names ("question", "options", "explanation").

Reply with JSON only:
{"exercises": [{"type": "choice", "word": "target word", "question": "question in ${TARGET_LANG}", "options": ["A", "B", "C"], "answer": "B", "explanation": "explanation in ${NATIVE_LANG}"}]}
