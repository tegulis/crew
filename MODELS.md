# Model seats: lineups, decisions, incidents, bans

The rules for the tiers and the seats live in [SPEC.md](SPEC.md) §5; this file is their state: the lineups the
shipped contexts hold, every seat change with its date and reason, the incident flags and the ban list. SPEC
links here and holds no log, because a design document must not grow with its dated evidence; that evidence is
also why this file exists in the root beside SPEC instead of inside it. The comments in the shipped contexts
carry the durable reasoning of a seat; the entries below carry the dated evidence.

## Lineups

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
| frontier z | `openrouter/minimax/minimax-m4` |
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

## Decision log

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
guards of the role prompts (SPEC §5) and, once it is visible, the provider that served the request (SPEC §10.14).

| Date | Model | Seat then | Kind | Remedy | Serving provider | State |
|---|---|---|---|---|---|---|
| 2026-12-03 | `openrouter/deepseek/deepseek-v4.1-flash-1017` | reviewer, fast d | deliberation loop: re-verification circled without acting until the user ended the session | the loop guards in the role prompts (2026-12-04) | unknown until SPEC §10.14 closes | flagged, keeps its seat |
| 2026-12-04 | `openrouter/z-ai/glm-5.3-flash` | judge, fast z | repeated-command loop: `mise run check` re-run in circles; its un-rooted runs drifted between the checkout and the worktree, so the results looked contradictory | the loop guards in the role prompts (2026-12-04), which bound the checks and name the worktree in the command | unknown until SPEC §10.14 closes | flagged, keeps its seat |

## Bans

None. A ban needs evidence the non-model remedies do not explain, and names the model, the reason and the date
it may return (SPEC §5).
