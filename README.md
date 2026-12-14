# AI Research Analyst

**[Compare the two runs](https://paulkim960.github.io/ai-research-analyst/?q=q03)** · [Inspect a failed ETF question](https://paulkim960.github.io/ai-research-analyst/?q=q10) · [View the source rows](source.json)

What happens when a small language model reads a Bitcoin price table, then answers the same questions by selecting Python tools? I ran both methods locally on the same eight daily observations. The browser replays the saved results, including the errors.

[![Saved run for a January 12 BTC price lookup, with a chart and a checked briefing](docs/preview.jpg)](https://paulkim960.github.io/ai-research-analyst/?q=q03)

## What changed

| Method | Correct facts | Correctly withheld | Rejected | Passed |
| --- | ---: | ---: | ---: | ---: |
| [Model reads the table](baseline-predictions.json) | 2 | 2 | 8 | **4/12** |
| [Model selects a tool](predictions.json) | 8 | 2 | 2 | **10/12** |

**A correct date can hide a wrong price.** On Q03 the model cited January 12 but copied January 10’s price. The lookup tool returned the correct value from January 12.

| [Direct answer · $46,818.16](https://paulkim960.github.io/ai-research-analyst/?q=q03&run=direct) | [Python lookup · $42,817.43](https://paulkim960.github.io/ai-research-analyst/?q=q03&run=tools) |
| --- | --- |
| ![Q03 rejected. The model cited January 12 but gave January 10’s price.](docs/direct-price.jpg) | ![Q03 verified. The price lookup returned the January 12 value.](docs/checked-price.jpg) |

**A correct calculation can still answer the wrong question.** On Q10 the model selected a transaction count for a question about ETF flows. The number matched the row, but the unit and the metric were wrong. Q09 also failed because the model selected the price peak instead of the final observation. Neither result entered the briefing.

<details>
<summary>Q10 · See why the checker rejected 367,870 as an ETF flow</summary>

[![The lookup returned 367,870 transactions. The source contains no ETF flow data.](docs/etf-mismatch.jpg)](https://paulkim960.github.io/ai-research-analyst/?q=q10)

</details>

<details>
<summary>Q06 · Trace the peak of 667,027 transactions to the January 13 row</summary>

[![Eight daily observations with the January 13 peak highlighted in the chart and source table.](docs/transaction-evidence.jpg)](https://paulkim960.github.io/ai-research-analyst/?q=q06)

</details>

## How the check works

```mermaid
flowchart TD
    A[BTC question] --> B[Model reads table]
    A --> C[Model picks tool]
    C --> D[Python reads source rows]
    B --> E{Answer and source match?}
    D --> E
    E -->|Yes| F[Model orders verified claims]
    E -->|No| G[Show rejected answer]
    E -->|Correct abstention| H[Withhold claim]
    F --> I[Brief with question IDs]
```

1. Read daily BTC `PriceUSD` and `TxCnt` observations for January 10–17, 2024 UTC. Reject missing, duplicated or misordered days. Round prices to cents before both runs.
2. In the direct run, Qwen sees the table and generates an answer and citation under a JSON grammar. In the tool run, Qwen sees the question and a menu of operations. [Python](tools_btc.py) resolves dates and executes the selected operation.
3. Score the output against a [separate reference specification](analyst.py). Nine questions require the exact answer and UTC date. Three require an abstention without a citation. A correct abstention earns a pass but produces no claim.
4. For each run, the model selects up to three verified observations in order. Python renders their checked values and question IDs into an extractive brief. Follow an ID in the demo to see its evidence.

These are twelve hand-written development cases, including examples used while developing the prompt. The two methods have different prompts and output constraints. The scores describe this exercise only. The checker knows the intended operations for these questions. It cannot verify arbitrary research, establish causality or support investment decisions.

## Replay offline

Python 3.10 or newer is enough to recheck the saved outputs. The interactive page uses static files and runs no inference in your browser.

```sh
python3 analyst.py --direct
python3 analyst.py
python3 -m unittest -v
python3 -m http.server 8000 --bind 127.0.0.1
```

Then open [localhost](http://127.0.0.1:8000/). To compare the raw evidence, see [direct results](baseline.json) and [tool results](data.json).

## Run local inference

The recorded runs used Python 3.11, llama-cpp-python 0.3.38 and [Qwen2.5-0.5B-Instruct, Q4_K_M](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF). The script checks the model’s SHA-256 before loading it. No API key is needed. A compatible C++ build environment may be required to install the Python package.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install llama-cpp-python==0.3.38
curl -fL 'https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/9217f5db79a29953eb74d5343926648285ec7e67/qwen2.5-0.5b-instruct-q4_k_m.gguf' -o qwen.gguf
python analyst.py --model qwen.gguf --direct --output rerun
python analyst.py --model qwen.gguf --output rerun
```

Add `--refresh` to each inference command to fetch the same historical window again. The default uses the saved snapshot. Temperature is zero with a fixed seed of 42. Different builds, hardware and data revisions can change the outputs.

## Data credit

[Coin Metrics Community Data](https://community-api.coinmetrics.io/v4/timeseries/asset-metrics?assets=btc&metrics=PriceUSD,TxCnt&start_time=2024-01-10&end_time=2024-01-17&frequency=1d) · [Data terms](https://github.com/coinmetrics/data#license) · [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/). This noncommercial example extracts eight rows, rounds prices for display and scoring, and derives comparisons. The model weights are downloaded separately.
