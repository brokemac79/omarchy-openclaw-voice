# Offline voice answers (experimental)

Use the **offline** assistant action for a one-turn answer from a local model.
Check that the review panel says **Local model · no tools** before sending.
The regular Local Voice Assistant still sends text to an OpenClaw agent.
Offline inference does not use Gateway chat, tools, history or remote fallback.
The surrounding companion still needs its normal connected, unlocked, ready
state; this is not a disconnected mode for the whole application.

1. Set up [local dictation and Piper](../README.md) first.
2. On Omarchy, install bubblewrap with working user namespaces and
   `--ro-bind-fd`, plus [llama.cpp](https://github.com/ggml-org/llama.cpp)
   with `/usr/bin/llama-completion` (completion interface as in b8390, **not**
   the interactive `llama-cli`). No runtime or model is bundled or downloaded.
3. Choose a trusted, single-file **ChatML** instruction GGUF such as a
   Qwen2.5 Instruct quantization. Verify its provenance, checksum, licence
   and CPU/RAM requirements. Use local storage and a regular file, not a
   symlink, URL, model ID or shell expression. Merge these fields into the
   companion config, replacing the example with the exact absolute path:

   ```json
   {
     "localAssistant": true,
     "offlineModel": "/opt/models/example-instruct.gguf"
   }
   ```

4. Restart the companion. Record, finish, review and explicitly send. Keep
   the panel open for speech; close it to interrupt. Remove `offlineModel`
   and restart to disable. Missing or incompatible dependencies can hide
   the option or fail a turn; there is no automatic retry through chat.

Each turn launches a CPU completion with a fresh network namespace, a
read-only system tree and model, and no inherited desktop or credential
environment. The prompt enters bubblewrap on stdin and becomes a private
tmpfs file, never an argument or host prompt file. The runner checks the
GGUF signature, not model safety or quality. It rejects ChatML delimiters
in drafts. Limits: 4,000 UTF-16 units of input, 4,096 tokens of context,
192 generated tokens, two minutes for inference and 600 UTF-16 units for
speech. Long inputs can exceed the token budget; replies can be cut short.
Answers may be wrong and are audible to bystanders.

`node --test test/offline.test.mjs` uses synthetic files and a mocked process.
It does not qualify a real sandbox, model, hardware or speech output.
