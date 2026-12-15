# Local LLM inference with vLLM + monitoring

This folder runs an open-weight LLM on your own NVIDIA GPU with [vLLM](https://docs.vllm.ai),
watches it with Prometheus + Grafana, and lets the attendance app ask questions about the
Excel sheets that `run.py` downloads.

```
 attendance_llm.py ──HTTP (OpenAI API)──▶ vLLM :8000 ──/metrics──▶ Prometheus :9090 ──▶ Grafana :3000
 load_test.py      ─┘                     (GPU)                     (alerts.yml)        (vLLM dashboard)
```

| File | What it is |
|---|---|
| `docker-compose.yml` | vLLM server, Prometheus, Grafana (+ optional GPU exporter) |
| `.env.example` | Model + memory presets for 8 / 12 / 16 / 24 GB GPUs |
| `prometheus/alerts.yml` | Starter alerts: server down, slow TTFT, queueing, KV cache full |
| `grafana/dashboards/vllm.json` | Dashboard, auto-loaded on Grafana start |
| `client/attendance_llm.py` | Ask questions about an attendance Excel file |
| `client/load_test.py` | Fire concurrent requests and print latency/throughput |

---

## 1. One-time setup (Windows + NVIDIA GPU)

vLLM only runs on Linux, so on Windows it runs inside Docker on WSL2.

1. Update your NVIDIA Windows driver (the normal Game Ready / Studio driver). Do **not**
   install a Linux driver inside WSL; the Windows driver is shared with WSL.
2. In PowerShell (admin): `wsl --install` then reboot. `wsl -l -v` should show version 2.
3. Install **Docker Desktop**, and in Settings tick *Use the WSL 2 based engine*.
4. Check the GPU is visible to containers:
   ```powershell
   docker run --rm --gpus all nvidia/cuda:12.8.0-base-ubuntu24.04 nvidia-smi
   ```
   You should see your card and its memory. If not, fix this first; nothing below will work.
5. Note your VRAM from `nvidia-smi` (e.g. `16376MiB` = 16 GB).

Native Linux: install the NVIDIA driver + [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html), then step 4.

## 2. Start it

```powershell
cd inference
copy .env.example .env     # then uncomment the preset that matches your VRAM
docker compose up -d
docker compose logs -f vllm   # first start downloads the model (several GB); wait for "Application startup complete"
```

Check it:

```powershell
curl http://localhost:8000/health
curl http://localhost:8000/v1/models -H "Authorization: Bearer change-me"
```

Open Grafana at http://localhost:3000 (admin / admin). The **vLLM inference** dashboard is the home page.

## 3. Use it on attendance data

```powershell
pip install -r inference/requirements.txt
python run.py                                    # downloads a sheet into downloads/
python inference/client/attendance_llm.py --question "Who was absent more than 3 days this month?"
python inference/client/load_test.py --concurrency 1 4 16 32
```

Run the load test with Grafana open and watch the panels move.

---

## 4. Choosing a model

Rule of thumb for VRAM: **weights + KV cache + ~1-2 GB overhead** must fit in
`total VRAM × gpu_memory_utilization`.

* **Weights** ≈ parameters × bytes per parameter.
  bf16 = 2 bytes, so a 4B model ≈ 8 GB. AWQ/GPTQ 4-bit ≈ 0.5-0.6 bytes, so a 7B model ≈ 5 GB.
* **KV cache** is everything left over. It holds the attention keys/values for every token
  of every in-flight request. More KV cache = more concurrent users and longer prompts.

| VRAM | Preset in `.env.example` | Why |
|---|---|---|
| 8 GB | Qwen2.5-3B-Instruct-AWQ, 4k context | 4-bit weights leave room for KV cache |
| 12 GB | Qwen2.5-7B-Instruct-AWQ, 4k context | Bigger model is noticeably better at following table instructions |
| 16 GB | Qwen3-4B-Instruct-2507, 8k context (default) | Full precision, strong small model, long enough for a month's sheet |
| 24 GB | Qwen2.5-7B-Instruct, 8k context | Full-precision 7B |

For this project the model mostly **reads a table and explains it**, so a small instruct model
is enough. Do the arithmetic (counts, percentages) in pandas and give the model the results;
`attendance_llm.py` does this in `quick_stats()`.

## 5. Key knobs (what each flag actually does)

| Flag (`.env`) | What it controls | Turn it up when | Cost of turning it up |
|---|---|---|---|
| `--max-model-len` (`MAX_MODEL_LEN`) | Longest prompt + answer one request may have | Sheets get truncated | Each request may claim more KV cache; vLLM refuses to start if even one max-length request can't fit |
| `--gpu-memory-utilization` | Share of VRAM vLLM pre-allocates (weights + KV cache) | You want more KV cache | Out-of-memory if the desktop/other apps also use the GPU. 0.80-0.88 on Windows |
| `--max-num-seqs` | Max requests decoded together in one batch | Throughput is low and KV cache is not full | Higher inter-token latency per user |
| `--enable-prefix-caching` | Reuse KV for identical prompt prefixes (same system prompt) | Always on here | Tiny memory overhead |
| `--tensor-parallel-size` | Split one model across N GPUs | You have 2+ GPUs | Needs fast GPU interconnect; keep 1 on a single card |
| `--dtype` / quantization | Precision of weights | Model doesn't fit | Some quality loss with 4-bit |

**Continuous batching** is the reason vLLM is fast: instead of waiting for a batch to finish,
it adds new requests into the running batch at every step. Decoding one token for 16 users costs
almost the same GPU time as for 1 user, because decoding is limited by reading weights from
memory, not by compute. So total throughput rises with concurrency until KV cache or compute runs out.

**Prefill vs decode.** Prefill processes the whole prompt in one go (compute-heavy, sets TTFT).
Decode produces one token at a time (memory-bandwidth-heavy, sets ITL). A 5,000-token attendance
table makes prefill expensive; a short answer keeps decode cheap.

**Request-side habits** (in the client):
* Always set `max_tokens`. An unbounded answer is unbounded latency.
* Stream (`stream=True`) for anything a person waits on; they see text after TTFT, not after E2E.
* Keep the system prompt byte-for-byte identical so prefix caching hits.
* Low `temperature` (0-0.3) for factual answers over data.

## 6. What to monitor and why

The dashboard is grouped by the question each row answers.

| Metric (Prometheus name) | Meaning | Healthy | If it's bad |
|---|---|---|---|
| TTFT `vllm:time_to_first_token_seconds` | Wait until first token: queue + prefill | p95 < 1-2 s for chat | Long prompts, or requests queueing |
| ITL `vllm:inter_token_latency_seconds` | Gap between streamed tokens | 15-50 ms on one GPU | Batch too big (`max-num-seqs`), or model too large for the card |
| E2E `vllm:e2e_request_latency_seconds` | Whole request | Depends on answer length | Check TTFT vs output length |
| Queue / prefill / decode time | Where E2E goes | Queue ≈ 0 | Queue > 0 means you are at capacity |
| `vllm:num_requests_running` / `_waiting` | Batch size / backlog | waiting ≈ 0 | Sustained waiting = need smaller model, more VRAM, or fewer users |
| `vllm:kv_cache_usage_perc` | KV cache fullness | < 80-90% | Near 100%: new requests wait, running ones are preempted |
| `vllm:num_preemptions_total` | Requests evicted from GPU and recomputed later | 0 | Raise `gpu_memory_utilization`, lower `max-num-seqs` or `max-model-len` |
| `vllm:prompt_tokens_total`, `vllm:generation_tokens_total` | Token throughput | Rises with load | Flat while waiting rises = saturated |
| Prefix cache hit rate | Share of prompt tokens reused | Higher is better | Make the system prompt stable and put variable data last |
| `vllm:request_success_total{finished_reason}` | Why requests ended | mostly `stop` | Many `length` = answers cut off by `max_tokens` |

Always look at **percentiles (p95/p99), not averages**. One slow request in twenty is what users remember.

**Finding your capacity:** run `load_test.py --concurrency 1 2 4 8 16 32`. Output tokens/s climbs, then
flattens; at the same point "waiting" and TTFT jump. That knee is how many concurrent users this card
can serve with acceptable latency. Measure it once per model/config change.

Prometheus alerts (http://localhost:9090/alerts) fire on: server down, p95 TTFT > 2 s, queue > 10,
KV cache > 95%, and any preemptions. Tune the thresholds after you know your baseline.

GPU utilisation/memory/temperature come from `dcgm-exporter`
(`docker compose --profile gpu-metrics up -d`), which only works on native Linux.
On Windows, use `nvidia-smi -l 1` or Task Manager → Performance → GPU.

## 7. Before hosting it for other people

* **Auth:** change `VLLM_API_KEY` and the Grafana password. Don't publish port 8000 to the internet;
  put it behind a reverse proxy with TLS if anything outside your machine needs it.
* **Data:** attendance data is personal data. Keeping inference local is the point of this setup;
  don't log full prompts anywhere shared.
* **Pin versions:** the image tag is pinned (`VLLM_IMAGE_TAG`). Upgrade deliberately and re-run the load test.
* **Evaluate quality, not just speed:** keep 10-20 real questions with known answers and re-check them
  whenever you change model or quantization.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `CUDA out of memory` at startup | Lower `GPU_MEMORY_UTILIZATION` or `MAX_MODEL_LEN`, or pick the smaller preset |
| "max seq len ... larger than the maximum number of tokens that can be stored in KV cache" | Lower `MAX_MODEL_LEN` or use an AWQ model |
| `could not select device driver "nvidia"` | GPU not exposed to Docker; redo setup step 4 |
| Grafana panels empty | http://localhost:9090/targets should show `vllm` **UP**; send a request so histograms have data |
| Model download is slow / 401 | Set `HF_TOKEN` in `.env` for gated models |
