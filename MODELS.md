# Model seats: lineups, decisions, incidents, bans

The rules for the tiers and the seats live in [SPEC.md](SPEC.md) §5; this file is their state: the lineups the
shipped contexts hold, every seat change with its date and reason, the incident flags and the ban list. SPEC
links here and holds no log, because a design document must not grow with its dated evidence; that evidence is
also why this file exists in the root beside SPEC instead of inside it. The comments in the shipped contexts
carry the durable reasoning of a seat; the entries below carry the dated evidence.

## Lineups

A lineup names each seat's model; the reasoning variant of each role is in the context (SPEC §5).

### `default`

| Seat | Model |
|---|---|
| lead | `openrouter/z-ai/glm-5.3` |
| maintain | `openrouter/z-ai/glm-5.3` |
| title | `openrouter/deepseek/deepseek-v4.1-flash-1017` |
| fast d | `openrouter/deepseek/deepseek-v4.1-flash-1017` |
| fast z | `openrouter/z-ai/glm-5.3-flash` |
| fast m | `openrouter/tencent/hy4-flash` |
| standard d | `openrouter/qwen/qwen3.8-27b` |
| standard z | `openrouter/z-ai/glm-5.3` |
| standard m | `openrouter/minimax/minimax-m3` |
| frontier d | `openrouter/deepseek/deepseek-v4-pro-0813` |
| frontier z | `openrouter/z-ai/glm-5.4` |
| frontier m | `openrouter/moonshotai/kimi-k3.1-pro` |

### `lyceum`

| Seat | Model |
|---|---|
| lead | `lyceum/z-ai/glm-5.3` |
| maintain | `lyceum/z-ai/glm-5.3` |
| title | `lyceum/z-ai/glm-5.3-flash` |
| fast d | `lyceum/deepseek/deepseek-v4-flash-0731` |
| fast z | `lyceum/z-ai/glm-5.3-flash` |
| fast m | `lyceum/minimax/minimax-m3.1-flash` |
| standard d | `lyceum/z-ai/glm-5.3` |
| standard z | `lyceum/qwen/qwen3.8-27b` |
| standard m | `lyceum/moonshotai/kimi-k2.7-code` |
| frontier d | `lyceum/qwen/qwen3.8-2.4t-a95b` |
| frontier z | `lyceum/z-ai/glm-5.3` |
| frontier m | `lyceum/moonshotai/kimi-k3.1-pro` |

### `codex`

| Seat | Model |
|---|---|
| lead | `openai/gpt-6.2-sol` |
| maintain | `openai/gpt-6.2-sol` |
| title | `openai/gpt-6-luna` |
| fast d | `openai/gpt-6-luna` |
| fast z | `openai/gpt-6.1-terra` |
| fast m | `openai/gpt-6-sol` |
| standard d | `openai/gpt-6.2-sol` |
| standard z | `openai/gpt-6.1-sol` |
| standard m | `openai/gpt-6.1-terra` |
| frontier d | `openai/gpt-6.3-astra` |
| frontier z | `openai/gpt-6.2-astra` |
| frontier m | `openai/gpt-6-astra` |

The reasoning variants are in the context, not here (SPEC §5): fast `low`, standard worker `medium` and reviewer and
judge `high`, frontier `high`, `lead` and `maintain` `high`, and `title` none. Every seat is OpenAI's, since this
context runs a ChatGPT Pro subscription through the `openai` provider; a reviewer shares its worker's lab, and the
report says so (SPEC §5). `gpt-6.1-terra` holds fast z and standard m, the cheapest model that fits both bars; the
decision log below says why `gpt-5.6-luna` does not replace one of them.

## Decision log

### 2026-12-17: the `codex` context rides a ChatGPT Pro subscription through the `openai` provider

Crew ships a third context for a personal ChatGPT Pro (Codex) subscription. OpenCode v2 signs in with ChatGPT through
its connect flow (`/connect` -> OpenAI) and charges the run to the plan, so models report no per-token cost
(https://opencode.ai/docs/providers, read 2026-12-17). The credential is a login in the context's OpenCode database,
not a key (SPEC §3 "Login providers"). The OpenCode the image pins, 2.4.3 (`src/crew/image/Dockerfile`), offers "Sign
in with ChatGPT" on the `openai` provider, beside two methods it labels legacy (its binary, read 2026-12-17).

Prices are per million input/output tokens from https://models.dev/api.json, read 2026-12-17. The "blended" column
is my own arithmetic, 500K input plus 100K output at the listed prices, used to rank seats against the bars; a
session on this route pays no per-token price. Above 272K the catalog lists higher prices (input doubled, output 1.5
times). OpenCode caps Astra and models before GPT-6.1 at 272,000 tokens, and the other GPT-6.1-and-newer models
(Terra, 6.1 Sol, 6.2 Sol) at 500,000 (https://opencode.ai/docs/providers and the per-model Codex windows at
https://developers.openai.com/codex/models, read 2026-12-17).

| Model | In | Out | Blended | Window |
|---|---|---|---|---|
| `openai/gpt-6-luna` | 0.10 | 0.50 | 0.10 | 272K |
| `openai/gpt-6.1-terra` | 1 | 5 | 1.00 | 500K |
| `openai/gpt-6-sol` | 2 | 10 | 2.00 | 272K |
| `openai/gpt-6.1-sol` | 2 | 10 | 2.00 | 500K |
| `openai/gpt-6.2-sol` | 2 | 10 | 2.00 | 500K |
| `openai/gpt-6.2-astra` | 8 | 40 | 8.00 | 272K |
| `openai/gpt-6.3-astra` | 8 | 40 | 8.00 | 272K |
| `openai/gpt-6-astra` | 10 | 50 | 10.00 | 272K |

Seats: fast takes the focused, high-volume Luna and the older, cheaper Terra and Sol; standard takes the mid-line
GPT-6.2 Sol, GPT-6.1 Sol and Terra; frontier takes the three Astra flagships. No flagship on this provider has the 1M window
the frontier bar asks for: every Astra caps at 272K, and the context says so. `title` takes Luna, the cheapest
input price. `lead` and `maintain` take the strongest standard model, GPT-6.2 Sol. Terra holds fast z and standard m.
Both sign-in lists of OpenCode's catalog also offer `gpt-5.6-luna`, a ninth model that would give fast z a model of
its own (https://models.opencode.ai/experimental/v2.0/api.json?include=openai-codex,openai-chatgpt, read 2026-12-17).
The seats keep Terra: OpenAI took GPT-5.6 Sol and Terra out of Codex's picker on 2026-12-02 and lists no GPT-5.6
model among its current ones (https://learn.chatgpt.com/docs/models, read 2026-12-17), so a seat on 5.6 Luna is
likely to break soon. All seats are one lab, so distinct models stand in for distinct labs as the cross-check
(SPEC §5).

`gpt-6-sol` holds only the fast m seat. It is not among the current models listed at
https://developers.openai.com/codex/models, which names it instead as the ChatGPT-sign-in replacement for the retired
`gpt-5.4`; providers.dev tracks `openai-codex/gpt-6-sol` as a ChatGPT-plan subscription model
(https://providers.dev/entries/openai-codex/gpt-6-sol), and models.dev lists `openai/gpt-6-sol` under OpenAI
(https://models.dev/models/openai/gpt-6-sol). OpenAI calls it a legacy model and notes that availability depends on
plan and client. These sources support a Pro sign-in serving it, so the seat stays; all three read 2026-12-17.

Reasoning: every model offers `low`, `medium`, `high`, `xhigh` and `max`, and Terra, Luna and GPT-6 Sol also offer
`none` (https://models.dev/api.json, read 2026-12-17). OpenCode's catalog lists `none` on the `openai-chatgpt` list
only. No model lists `ultra`. Levels follow SPEC §5: fast `low`, standard worker `medium` and reviewer and judge
`high`, frontier `high`, `lead` and `maintain` `high`; `title` names none. No seat takes `xhigh` or `max`, which
reason far into the output budget. The tiers follow the model descriptions at
https://developers.openai.com/codex/models, read 2026-12-17.

The plan is a Pro tier: Pro 100, Pro 200 and Pro 500 cost 100, 200 and 500 USD a month and share a weekly allowance
with no five-hour limit (https://help.openai.com/en/articles/9793128-about-chatgpt-pro-tiers, read 2026-12-17).
Retention is the difference from `default` and `lyceum`. ZDR is an API and qualifying-organization setting, not one
a personal-plan login can take (https://openai.com/business-data and
https://developers.openai.com/api/docs/guides/your-data, read 2026-12-17). Personal Free, Plus and Pro accounts share
content for training by default; the opt-out is Settings -> Data controls -> "Improve the model for everyone", or
the Privacy Portal, and Codex on a personal account follows that preference
(https://help.openai.com/en/articles/5722486 and
https://help.openai.com/en/articles/7730893-data-controls-in-chatgpt, read 2026-12-17). No request field sets it, so
the context sends no `body`. Do not put work that must not train a model on this context.

### 2026-12-09: every agent of `default` names a reasoning level

Crew sent no reasoning field, so each seat reasoned at its model's default. https://openrouter.ai/api/v1/models, read
2026-12-09, gives each model's `supported_efforts` and `default_effort`, and OpenCode 2.4.3 offers the same names as
variants (its `/api/model` listing the same day):

| Model | Levels offered | Default |
|---|---|---|
| `z-ai/glm-5.3`, `z-ai/glm-5.3-flash`, `z-ai/glm-5.4` | low, high, max (reasoning cannot be switched off) | max |
| `deepseek/deepseek-v4.1-flash-1017`, `deepseek/deepseek-v4-pro-0813` | none, low, high, max | high |
| `moonshotai/kimi-k3.1-pro` | none, low, high, max | max |
| `qwen/qwen3.8-27b` | none, low, medium, xhigh | xhigh |
| `tencent/hy4-flash` | on or off (`none`, `thinking`) | on |
| `minimax/minimax-m3` | on or off (`none`, `thinking`) | not stated |

`max` and `xhigh` let a model reason up to about 95% of the output limit, `high` 80%, `medium` 50%, `low` 20%
(https://openrouter.ai/docs/guides/best-practices/reasoning-tokens.md, read 2026-12-09). At the prices of the entry
below, output costs 2.3 (GLM 5.3 Flash) to 34 (Qwen3.8 27B, DeepSeek V4 Pro 0813, Kimi K3.1 Pro) times as much as
input. Both incidents below ran at the defaults: DeepSeek V4.1 Flash 1017 at `high`, GLM 5.3 Flash at `max`. The
levels now follow SPEC §5. Captured on a local server, a variant reached OpenRouter as `reasoning: {"effort": "high"}`
or `{"enabled": true}`, and a variant the model does not offer (`glm-5.3#medium`) stopped the session.

`lyceum` names none: its API reference says `reasoning_effort` levels other than `"none"` are forwarded and "not
reliably graded", that reasoning cannot be switched off on Kimi K2.7 Code and Qwen3.8 2.4T, that `"none"` moves it
into the answer on GLM 5.3 and GLM 5.3 Flash, and that every seated model reasons by default
(https://docs.lyceum.technology/llms-full.txt, read 2026-12-09).

### 2026-12-05: `default` ignores the providers that have Safety Retention endpoints

`zdr: true` admits Safety Retention endpoints unless the OpenRouter account says "ZDR only"
(https://openrouter.ai/docs/guides/features/zdr.md, read 2026-12-05), and the API's `provider` object has no field
for that choice (https://openrouter.ai/openapi.json, read 2026-12-05). It has `ignore`, whose base slug matches every
endpoint of a provider (https://openrouter.ai/docs/guides/routing/provider-selection.md, read 2026-12-05). In
https://openrouter.ai/api/v1/endpoints/zdr, read 2026-12-05, every endpoint marked `safety_retention` belongs to
`google-vertex` or `openai`. `openai` has no other endpoint there; the others of `google-vertex` serve Anthropic's
models, whose only other provider in that list is `amazon-bedrock`, where a copy of the context then reaches them. Of
the seated models only DeepSeek V4.1 Flash 1017 loses an endpoint, its Google Vertex one, so no seat and no price of
the entry below changes.

`lyceum` sends nothing: neither the API reference (https://docs.lyceum.technology/docs/inference/serverless.md) nor
any other page of the docs (https://docs.lyceum.technology/llms-full.txt) names a retention parameter or setting,
both read 2026-12-05. The statements SPEC §3 cites are those of https://lyceum.technology/legal/terms/ (the terms of
October 2026) and https://lyceum.technology/legal/, read 2026-12-05. The legal page says Schedule 1 of the DPA holds
zero data retention for inference (https://lyceum.technology/llms-full.txt, read 2026-12-05); the DPA sits in
Lyceum's trust center and was not read.

### 2026-12-04: `default` routed to zero-data-retention endpoints, cheapest first

`default` sent each request to whichever OpenRouter provider default routing picked, `data_collection` was `allow`,
and the prices of the entry below were those of single endpoints. The context now sets OpenRouter's routing
(https://openrouter.ai/docs/guides/routing/provider-selection.md, read 2026-12-04). `zdr: true` and
`data_collection: "deny"` admit only endpoints that store no prompts after processing and train on none, with two
exceptions (https://openrouter.ai/docs/guides/features/zdr.md, read 2026-12-04): Safety Retention endpoints, which
may keep prompts to prevent abuse and are admitted unless the account's privacy settings say "ZDR only", the default
of self-serve accounts being to allow them; and OpenRouter's screening of all traffic for CSAM. `sort: "price"`
tries the admitted endpoints cheapest first, so a seat's price is that of its cheapest one. Only `default` changes:
`lyceum` has one provider and no routing.

Prices are from the public list of ZDR endpoints, https://openrouter.ai/api/v1/endpoints/zdr, read 2026-12-04,
restricted to endpoints that take `tools` and have no service tier: `sort` does not admit `flex` endpoints (the
`:floor` variant does), and no `priority` endpoint of a seated model is cheaper. The models without a ZDR endpoint
were checked at https://openrouter.ai/api/v1/models/<model>/endpoints the same day: the only endpoint of MiniMax M4
is MiniMax's own, that of Qwen4 Max is Alibaba's. Of the seated models, only DeepSeek V4.1 Flash 1017 has a Safety
Retention endpoint (Google Vertex, blended 0.27), which price order reaches after its cheaper ones fail. Blended as
before (500K in, 100K out). "Quant." and "Context" are those of the priced endpoint; most of the cheapest are 4-bit.
OpenRouter does not say whether `sort: "price"` ranks by input, output or a mix. Ranked by input or by output, no
seat changes, but some first endpoints do: GLM 5.3 by input costs 0.175 (Wafer), DeepSeek V4 Pro 0813 by output
0.910 (DeepInfra) and Kimi K3.1 Pro by output 1.340 (Doubleword).

Fast bar:

| Model | Cheapest ZDR endpoint | Quant. | In | Out | Context | Blended |
|---|---|---|---|---|---|---|
| `z-ai/glm-5.3-flash` | Relace | fp4 | 0.0356 | 0.0815 | 1M | 0.026 |
| `deepseek/deepseek-v4.1-flash-1017` | Sail Research | fp4 | 0.02 | 0.20 | 1M | 0.030 |
| `tencent/hy4-flash` | Pearl Research | fp8 | 0.05 | 0.20 | 1M | 0.045 |
| `deepseek/deepseek-v4-flash-0731` | DeepInfra | fp8 | 0.06 | 0.18 | 1M | 0.048 |
| `qwen/qwen4-35b-a3b` | Venice | fp8 | 0.04 | 0.30 | 488K | 0.050 |
| `xiaomi/mimo-v2.6-flash` | Cohere | fp8 | 0.14 | 0.28 | 1M | 0.098 |
| `minimax/minimax-m3.1-flash` | Inferact vLLM | nvfp4 | 0.135 | 0.54 | 1M | 0.121 |
| `qwen/qwen3.7-flash` | none | | | | | |

Seats: unchanged. Qwen4 35B A3B, listed on 2026-12-03 and not yet in the rankings, costs 0.005 more than Hy4 Flash
and has 488K at that price.

Standard bar:

| Model | Cheapest ZDR endpoint | Quant. | In | Out | Context | Blended |
|---|---|---|---|---|---|---|
| `qwen/qwen3.8-27b` | Near AI | fp8 | 0.04 | 1.35 | 256K | 0.155 |
| `z-ai/glm-5.3` | Relace | fp4 | 0.0698 | 1.32 | 1M | 0.167 |
| `minimax/minimax-m3` | CoreWeave | fp4 | 0.23 | 0.96 | 256K | 0.211 |
| `xiaomi/mimo-v2.6-pro` | DeepInfra | fp8 | 0.387 | 0.783 | 1M | 0.272 |
| `moonshotai/kimi-k2.6` | DigitalOcean | unknown | 0.57 | 2.40 | 256K | 0.525 |
| `deepseek/deepseek-v4-pro` | Relace | fp4 | 0.7674 | 1.501 | 1M | 0.534 |
| `moonshotai/kimi-k2.7-code` | CoreWeave | int4 | 0.60 | 3.00 | 256K | 0.600 |
| `tencent/hy4` | DeepInfra | fp8 | 0.834 | 2.501 | 1M | 0.667 |
| `qwen/qwen3.7-plus` | none | | | | | |

Seats: unchanged, in the same order. A request longer than 256K needs another endpoint of Qwen3.8 27B (the
cheapest with more is Nebius, 976K, 0.525) or of MiniMax M3 (Parasail, 1M, 0.270).

Frontier bar, the lab flagships with a 1M context window:

| Model | Cheapest ZDR endpoint | Quant. | In | Out | Context | Blended |
|---|---|---|---|---|---|---|
| `deepseek/deepseek-v4-pro-0813` | Relace | fp4 | 0.1307 | 4.40 | 1M | 0.505 |
| `moonshotai/kimi-k3.1-pro` | Relace | fp4 | 0.2403 | 8.152 | 1M | 0.935 |
| `z-ai/glm-5.4` | PrimeIntellect | unknown | 1.20 | 4.00 | 1M | 1.000 |
| `anthropic/claude-opus-5.5` | Amazon Bedrock | unknown | 4.00 | 20.00 | 976K | 4.000 |
| `minimax/minimax-m4` | none | | | | | |
| `qwen/qwen4-max` | none | | | | | |
| `qwen/qwen3.8-max-0902` | none | | | | | |

Seats: z moves from MiniMax M4, which has no ZDR endpoint, to GLM 5.4, Z.ai's flagship and the third cheapest
flagship; d keeps DeepSeek V4 Pro 0813 and m keeps Kimi K3.1 Pro. No second DeepSeek seat: the April snapshot
(`deepseek/deepseek-v4-pro`, Relace, fp4, 1M, 0.534; 0.508 on a second read the same day) costs about half of GLM
5.4, but 0813 superseded it, so it is no flagship, and it would make the frontier pair two snapshots of one model:
a frontier worker and its reviewer would share one lab and one model's errors. `lead`, `maintain` and `title` keep
their models: GLM 5.3 is still the strongest standard model, and DeepSeek V4.1 Flash 1017 still has the lowest input
price (0.02).

With `sort: "price"`, the provider that serves a seat first is the one in these tables. Fallbacks are not recorded
(SPEC §5, incidents).

### 2026-12-04: the seats re-derived under the tier bars

The tiers stopped being price bands and became bars (SPEC §5); every seat of both shipped contexts was
re-derived from research made this day. Sources: the OpenRouter catalog at https://openrouter.ai/models and its
usage rankings at https://openrouter.ai/rankings, the Lyceum catalog at https://lyceum.technology/models.md
(the markdown twin of https://lyceum.technology/models/) and its API reference at
https://docs.lyceum.technology/docs/inference/serverless.md, all read on 2026-12-04. The Lyceum page states its
prices are the platform's of 5 October 2026. The "blended" column in the tables below is my own arithmetic, not
a catalog figure: 500K input plus 100K output tokens at the listed prices, a coding-agent-shaped call. Popularity
is the weekly token count on OpenRouter.

`default` was derived from the popular models of the popular labs on OpenRouter. Fast bar candidates, prices in
USD per million tokens in and out:

| Model | Lab | In | Out | Context | Blended | Popular |
|---|---|---|---|---|---|---|
| `z-ai/glm-5.3-flash` | Z.ai | 0.0356 | 0.0815 | 1M | 0.026 | rank 4, 11.7T tokens/week |
| `deepseek/deepseek-v4.1-flash-1017` | DeepSeek | 0.02 | 0.20 | 1M | 0.030 | rank 1, 110.9T tokens/week |
| `tencent/hy4-flash` | Tencent | 0.05 | 0.20 | 1M | 0.045 | rank 2, 16.1T tokens/week |
| `xiaomi/mimo-v2.6-flash` | Xiaomi | 0.0625 | 0.20 | 1M | 0.051 | rank 20 |
| `minimax/minimax-m3.1-flash` | MiniMax | 0.135 | 0.54 | 1M | 0.122 | rank 7, 4.9T tokens/week |
| `qwen/qwen3.7-flash` | Qwen | 0.03 | 0.13 | 1M | 0.028 | older generation, not in the rankings |

Seats: z keeps GLM 5.3 Flash, the cheapest flash model of the pool; d keeps DeepSeek V4.1 Flash 1017, the second
cheapest and the most used model on the platform; m takes Tencent Hy4 flash, the cheapest third flash model of a
lab no other seat holds, and MiniMax M3.1 Flash leaves the seat at about 2.7 times its blended cost. No second
DeepSeek seat: the next DeepSeek flash (`deepseek-v4-flash-0731`, 0.046 in / 0.27 out) costs more than Hy4.

Standard bar candidates, standard and not flash:

| Model | Lab | In | Out | Context | Blended | Popular |
|---|---|---|---|---|---|---|
| `qwen/qwen3.8-27b` | Qwen | 0.035 | 1.50 | 1M | 0.168 | the grey zone: a 27B dense model clears the bar |
| `z-ai/glm-5.3` | Z.ai | 0.0697 | 1.40 | 1M | 0.175 | rank 11 |
| `minimax/minimax-m3` | MiniMax | 0.23 | 0.96 | 1M | 0.211 | |
| `qwen/qwen3.7-plus` | Qwen | 0.32 | 1.28 | 1M | 0.288 | older generation |
| `tencent/hy4` | Tencent | 0.417 | 1.251 | 1M | 0.334 | |
| `moonshotai/kimi-k2.6` | Moonshot | 0.39 | 1.80 | 262K | 0.375 | |
| `moonshotai/kimi-k2.7-code` | Moonshot | 0.60 | 3.00 | 262K | 0.600 | |
| `deepseek/deepseek-v4-pro` | DeepSeek | 0.89 | 1.507 | 1M | 0.596 | the April snapshot, superseded by 0813 |

Seats: d takes the compact Qwen, the cheapest model that clears the standard bar, and DeepSeek V4 Pro 0423
leaves the seat at about 3.5 times its blended cost; z keeps GLM 5.3; m keeps MiniMax M3, the third cheapest.
No second Qwen seat: Qwen 3.7 Plus costs more than MiniMax M3.

Frontier bar candidates, the lab flagships with a 1M context window:

| Model | Lab | In | Out | Context | Blended | Popular |
|---|---|---|---|---|---|---|
| `deepseek/deepseek-v4-pro-0813` | DeepSeek | 0.2951 | 4.40 | 1M | 0.588 | the GA release of DeepSeek V4 Pro |
| `minimax/minimax-m4` | MiniMax | 0.80 | 3.10 | 1M | 0.710 | MiniMax's flagship, 2.74T total, 66B active |
| `moonshotai/kimi-k3.1-pro` | Moonshot | 0.2403 | 8.152 | 1M | 0.935 | rank 8, 4.5T tokens/week, Moonshot's flagship |
| `z-ai/glm-5.4` | Z.ai | 1.20 | 4.00 | 1M | 1.000 | Z.ai's flagship |
| `qwen/qwen4-max` | Qwen | 1.425 | 4.275 | 1M | 1.140 | the flagship of the Qwen4 series |
| `qwen/qwen3.8-max-0902` | Qwen | 2.00 | 6.00 | 1M | 1.600 | a snapshot of Qwen3.8 Max |
| `anthropic/claude-opus-5.5` | Anthropic | 4.00 | 20.00 | 1M | 4.000 | Anthropic's flagship, 5.6 times Kimi at the blended rate |

Seats: d keeps DeepSeek V4 Pro 0813, the cheapest model that clears the bar; z takes MiniMax M4, second
cheapest, and GLM 5.4 leaves the seat at about 40 percent more than M4 at the blended rate; m keeps Kimi K3.1
Pro, third cheapest. No second DeepSeek seat: the 0423 snapshot would save about 16 percent over M4 and pair two
snapshots of one model as the frontier pair. Amazon Ergo 1.0 (0.85 in / 2.65 out, blended 0.690) misses the
pool rule: it is the only model of its lab on the platform, not one of the popular open-lab models the bars
name. The free Nemotron variants are out: the jail disables free models.

`lyceum` was derived from the same pages' Lyceum data, prices in USD per million tokens. Fast bar:

| Model | Lab | In | Out | Context | Blended |
|---|---|---|---|---|---|
| `z-ai/glm-5.3-flash` | Z.ai | 0.20 | 0.50 | 1M | 0.150 |
| `deepseek/deepseek-v4-flash-0731` | DeepSeek | 0.25 | 0.30 | 1M | 0.155 |
| `minimax/minimax-m3.1-flash` | MiniMax | 0.30 | 1.20 | 1M | 0.270 |
| `deepseek/deepseek-v4.1-flash` | DeepSeek | 0.33 | 1.30 | 1M | 0.295 |
| `qwen/qwen3.8-27b-instant` | Qwen | 0.40 | 2.40 | 256K | 0.440 |
| `z-ai/glm-5.3-flash-instant` | Z.ai | 0.20 | 0.50 | 1M | 0.150 |

Seats: all three keep their models, the three cheapest flash-class models of three labs. No second seat for one
lab: the GLM 5.3 Flash Instant variant holds the same price as the seat Z.ai already holds, and DeepSeek V4.1
Flash costs more than MiniMax's flash.

Standard bar:

| Model | Lab | In | Out | Context | Blended |
|---|---|---|---|---|---|
| `qwen/qwen3.8-27b` | Qwen | 0.40 | 2.40 | 256K | 0.440 |
| `moonshotai/kimi-k2.7-code` | Moonshot | 1.25 | 4.50 | 256K | 1.075 |
| `z-ai/glm-5.3` | Z.ai | 1.40 | 4.40 | 1M | 1.140 |
| `qwen/qwen3.8-2.4t-a95b` | Qwen | 2.50 | 6.00 | 256K | 1.850 |

Seats: d takes GLM 5.3, the cheapest model that clears the bar once flash models are excluded: DeepSeek's only
non-retired models on the catalog are flash. DeepSeek V4.1 Flash leaves the seat and the provider's model list;
it is flash and never met the standard bar. z keeps the compact Qwen, m keeps Kimi K2.7 Code.

Frontier bar, the lab flagships with a 1M context window:

| Model | Lab | In | Out | Context | Blended |
|---|---|---|---|---|---|
| `moonshotai/kimi-k3.1-pro` | Moonshot | 2.00 | 10.00 | 1M | 2.000 |
| `qwen/qwen3.8-2.4t-a95b` | Qwen | 2.50 | 6.00 | 256K | 1.850 |
| `z-ai/glm-5.3` | Z.ai | 1.40 | 4.40 | 1M | 1.140 |

Seats: all three keep their models. Kimi K3.1 Pro is the only catalog model that clears the frontier bar: a lab
flagship with a 1M window. The Qwen flagship misses the window on this catalog at 256K and holds its seat as
the closest the catalog offers; GLM 5.3 is Z.ai's best here, not the lab's flagship, which the catalog does not
offer. DeepSeek's flagship line is retired on the catalog (`deepseek-v4-pro-0813` is in its retired list), so
no DeepSeek frontier seat. A second Moonshot seat (Kimi K2.7 Code) would save nothing over GLM 5.3.

`lead`, `maintain` and `title`: `lead` and `maintain` keep GLM 5.3 in both contexts; the standard bar decides
on quality for price, and their token use is small next to the workers' (SPEC §5), so the strongest standard
model carries the flow. `title` keeps DeepSeek V4.1 Flash 1017 on `default`, the cheapest input price of the
pool, and moves to GLM 5.3 Flash on `lyceum`: a session-naming call is input-dominated, and its input (0.20)
undercuts the seat's former model (0.25).

The cost aim the seat review serves: an average coding session approaches subscription economics, a ~100 USD a
month flat plan as the reference, without sacrificing quality. The session of 2026-12-04 spent over 20 USD,
which set this aim; the loop incidents below are part of that cost.

## Incidents

Each incident is a flag with its kind, never a ban on its own. The first remedies are not the model: the loop
guards of the role prompts (SPEC §5). An entry names the model only, not the serving provider (SPEC §5).

| Date | Model | Seat then | Kind | Remedy | State |
|---|---|---|---|---|---|
| 2026-12-03 | `openrouter/deepseek/deepseek-v4.1-flash-1017` | reviewer, fast d | deliberation loop: re-verification circled without acting until the user ended the session | the loop guards in the role prompts (2026-12-04) | flagged, keeps its seat |
| 2026-12-04 | `openrouter/z-ai/glm-5.3-flash` | judge, fast z | repeated-command loop: `mise run check` re-run in circles; its un-rooted runs drifted between the checkout and the worktree, so the results looked contradictory | the loop guards in the role prompts (2026-12-04), which bound the checks and name the worktree in the command | flagged, keeps its seat |

## Bans

None. A ban needs evidence the non-model remedies do not explain, and names the model, the reason and the date
it may return (SPEC §5).
