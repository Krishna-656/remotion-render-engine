# Pocket TTS Client

Automated zero-leak client for `Krishna-656/pocket-tts-worker` and `Krishna-656/tts-vault`.

## Environment Variables

- `VAULT_PAT`: GitHub PAT with access to `pocket-tts-worker` (Actions/Contents) and `tts-vault` (Contents/Releases).
- `TTS_SECRET_KEY`: The same Fernet key configured in `pocket-tts-worker` Secrets.

## Available Voices (`tts-vault/voices/`)

- `v1`..`v5` (24 kHz mono Telugu voice references).

## Example

```bash
python services/pocket-tts-client/tts_client.py \
  --voice v1 \
  --text "నమస్కారం, ఇది ఆటోమేటెడ్ తెలుగు వాయిస్ టెస్ట్." \
  --output out.wav
```
