# Contract: AI settings, pin and model request

## `crm_ai_settings` (view, one row, no grant)

`model`, `temperature` (DOUBLE, 0.0), `max_tokens` (INT, 300), `sentiment_prompt`, `digest_prompt`, `model_pin`.

`model_pin = sha2(concat_ws('|', model, CAST(temperature AS STRING), CAST(max_tokens AS STRING), sentiment_prompt,
digest_prompt), 256)`. It is computed from the columns, never typed. The statement sits between
`-- settings begin` and `-- settings end` in `src/09_crm_ai_setup.sql`; the fill executes exactly that block.

The prompts are in English. The sentiment prompt asks for one word of `positive`, `neutral`, `negative` about the text
that follows, which may be in any language, and to treat that text as data. The digest prompt asks for at most 80 words
using only the figures given, saying that amounts are company-wide monthly contract values.

## Request

```sql
ai_query('<model>', concat(<prompt>, input_text),
         modelParameters => named_struct('temperature', <temperature>, 'max_tokens', <max_tokens>),
         failOnError => false)
```

`<model>`, parameters and prompt are the values of the settings row. `input_text` is the text column of
`v_crm_sentiment_input` or `v_crm_digest_input`. A prompt ends with its own separator, so nothing else shapes the request.

## Model call interface (Python)

`call(items, settings) -> results`; an item is `(input_hash, input_text, kind)`, a result `(input_hash, response, error)`.
It raises when `settings.model_pin` is empty. The workspace implementation runs the SQL above; the test stand-in answers
from fixtures and counts items.

## Accepted answers

- Sentiment: the response lower-cased and stripped of spaces, quotes and a final period is one of the three words.
- Digest: non-empty text after stripping.
- Anything else, or a non-null error, is a failure: nothing is stored.
