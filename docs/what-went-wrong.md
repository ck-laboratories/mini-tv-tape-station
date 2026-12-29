# What went wrong

The working version is five wires, a printed box and an app. Getting there took a few wrong turns.

## The wiring

| What I believed | What was true | What it taught me |
|---|---|---|
| The TV's ribbon cable has 8 wires at 1.0 mm. | It has 16, at about 0.5 mm. I had already bought the wrong ribbons. | Measure the part before buying something to fit it. |
| A multimeter would show which pin is +. | The readings were fiddly to take, and none of them settled it. | When the tool can't answer the question, change the tool. |
| The Pico had found the tape. | It was seeing its own leakage. The RP2350 chip has a known fault where an input can leak current and read wrong. | Test with nothing connected first. If you still get a result, it's coming from your setup. |
| Ground was connected. | The black wire was on SGND. The tape needed the GND pin at the other end. | One wrong ground makes every other reading meaningless. |
| Three pins stuck low meant a short. | They went high when the tape came off and low when it went back on. It was the tape. | Change one thing and watch what moves. |
| From photos online, I worked out that the tape goes MGA side up. | It works label side up. | A good theory still has to pass a test on the real part. |

## The test that settled it

Instead of guessing which pin was +, `id_tape.py` feeds the likely pin from an ordinary Pico signal pin for a moment and asks the chip for its ID. The right answer only comes back if power, ground and all three signals are correct.

It came back `c2 20 15` three times in a row.

## The dock

| What I believed | What was true | What it taught me |
|---|---|---|
| The board sits 3.2 mm above the tape. I guessed from photos. | It's 2.0 mm. | A guess in a drawing looks just as official as a measurement. |
| The socket is in the middle of the tape. | It's 1.75 mm off center. The first test piece showed the tape leaning on one wall. | Print the small piece first. It cost 6 g instead of 50. |
| The tape's spring flap would stop a flipped tape. | The off-center socket does it better. Flipped, the tape misses by twice the offset and hits the wall. | The thing that broke the design can become the feature. |

![The first test piece, with the tape against the left wall](fit-piece.jpg)

## The app

| What I believed | What was true | What it taught me |
|---|---|---|
| It passed every simulated test, so it was ready. | Closing one window made it drop the tape while another window was open. It showed up on the first real run. | A simulator only tests what you thought of. |
| My new test proved the fix. | The test passed on the broken version too. | Run a new test on the old code first. If it doesn't fail, it isn't testing anything. |
| A tape pulled out mid-recording would look broken. | It could pass for a finished one, because the first page was written first. | Write the part that says "finished" last. |
