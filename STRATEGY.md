# Strategy

This bot trades ETH, SOL and RAY against BTC on 15-minute candles. It starts
with 1 BTC of paper money and the score is the final BTC multiplied by one
minus the worst drawdown, so the strategy is deliberately conservative: it
would rather miss a move than ride a deep drawdown, and it never risks more
than a modest share of holdings on any single entry.

## Trend signal

For each asset separately, the bot keeps the history of closing prices quoted
in BTC and maintains two moving averages: a short average over the last 12
candles (about 3 hours) and a long average over the last 48 candles (about
12 hours). Both averages are computed from exact integer prices, and the two
averages are compared by cross-multiplication, so no floating-point arithmetic
is ever involved and the same input always produces the same output.

## Buying

The bot buys when the short average crosses above the long average and the
latest candle closed up (close above open). The upward cross says the recent
trend has turned up relative to the longer trend; requiring an up candle as
well filters out crosses that happen on a flat or falling candle. The cross
must also be a real one, not a hairline touch: at the crossover candle the
short average has to beat the long average by at least 0.1 percent. In the
practice-window backtest, hairline crosses in a flat market whipsawed the
bot in and out and bled away the 0.3 percent fee on every round trip, so
they are skipped.

Each buy spends 25 percent of total holdings. The bot only buys an asset it
does not already hold, and it never has more than three positions open at
once (counting orders still waiting to fill), so total exposure stays capped
even if all three assets signal at the same time.

## Selling

A position is sold in full (100 percent) as soon as any one of three things
happens:

- the short average crosses back below the long average (the trend that
  justified the entry is gone);
- the price falls 3 percent below the entry price (stop-loss);
- the price rises 5 percent above the entry price (take-profit).

The stop-loss and take-profit are deliberately asymmetric in the
conservative direction: losses are cut at 3 percent while winners are only
banked at 5 percent, and the crossover exit catches slow drifts that never
reach either band. After a sale fills, the bot does not buy that asset again
for four candles, to avoid whipsawing in and out of a choppy market.

## Fill tracking

An order decided on one candle fills at the open of that asset's next
candle. The bot therefore only treats a position as held once the next
candle for that asset arrives at exactly the expected time, fifteen minutes
later, and it records the entry price as that candle's open (the actual fill
price). If the next candle arrives later than expected, the order was
rejected and nothing changed: a rejected buy leaves the bot flat, a rejected
sell leaves the position held. While an order is waiting to fill, the bot
makes no further decision for that asset.

## Determinism and safety

The bot is fully deterministic: no randomness, no wall-clock time, no
network access. It answers every input line exactly once, writes nothing to
standard error, and exits cleanly when standard input ends. It never trades
more than the rules allow and never chases a move: if no signal appears, it
simply holds.
