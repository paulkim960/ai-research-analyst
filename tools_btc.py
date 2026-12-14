"""Map a model-selected operation to a value and its supporting row."""

import re

OPERATIONS = ("price", "transactions", "lowest_price", "highest_price",
              "lowest_transactions", "highest_transactions", "unavailable")
ROUTER = """You choose a tool for a Bitcoin question. Respond with exactly one tool name.
price = look up the price in USD on a day
transactions = look up the number of transactions on a day
lowest_price = date with the lowest price
highest_price = date with the highest price
lowest_transactions = date with the lowest transaction count
highest_transactions = date with the highest transaction count
unavailable = causes, fund flows, or other unsupported data
Examples
How many transactions happened yesterday? transactions
How much did BTC cost on May 3? price
When did the price peak? highest_price
What led to this decline? unavailable
Which day had the fewest transfers? lowest_transactions
What did investors buy? unavailable"""


def execute(rows, question, operation):
    """The model supplies the operation. Never read a question ID or a gold label."""
    if operation not in OPERATIONS:
        raise ValueError("Unknown operation")
    if operation == "unavailable":
        return {"answer": "NA", "source": "NA"}
    metric = "price" if operation.endswith("price") else "tx"
    if "_" in operation:
        pick = min if operation.startswith("lowest") else max
        day = pick(rows, key=lambda r: r[metric])["date"]
        return {"answer": day, "source": day}
    dates = re.findall(r"\b\d{4}-\d{2}-\d{2}\b", question)
    if not dates and "final day" in question.lower():
        dates = [rows[-1]["date"]]
    if len(dates) == 1:
        for row in rows:
            if row["date"] == dates[0]:
                value = row[metric]
                return {"answer": f"{value:.2f}" if metric == "price" else str(value),
                        "source": row["date"]}
    return {"answer": "NA", "source": "NA"}
