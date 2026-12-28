# Shaders prepare themselves ahead: what is open

## Summary

Built and in main: how it works and what holds is [the contract](../../Architecture/Shader_Preparation.md). Open are the
app's own list, which the lead makes before the next public release, three proofs and the look. The operator's wish it
answers is in [QoL](../QoL.md).

## Index

- [What the operator asked for](#what-the-operator-asked-for)
- [For the next public release](#for-the-next-public-release)
- [Still to prove](#still-to-prove)

## What the operator asked for

23 Dec: "That could be accomplished in the background or a visible small themed Shader Compilation step which is
increasingly common nowadays. Could even compile in the settings menu but would need interupption and resume
resilience."

## For the next public release

In this order, as the [build guide](../../Guides/GitHub_Remote_Build.md#the-shader-list-before-a-release) says:

- [ ] The whole list, made on an idle machine when the core and the presets are merged, and proved. The lead's.
- [ ] The release build asks `tools/shader_recipes.py --check` and refuses a stale list. Not before the list is there:
  it would refuse every build.
- [ ] With the first frozen build: both files lie in the package, and one start of each product writes the `ready` file
  of its own name.

## Still to prove

The tool is `tools/shader_preparation_proof.py`; what it holds already is in [the
contract](../../Architecture/Shader_Preparation.md#proof).

- [ ] Killed in mid-compile and started again, the preparer repeats at most the compile in flight.
- [ ] A cold start of every mode, with and without preparation, beside each other.
- [ ] The saver starts while the preparer compiles, and no frame of it comes later.
- [~] The strip in Settings and Guided Setup, and the line on the saver's card: look at both as pictures in a light and
  a dark theme, the strip at the narrowest Settings width too.
