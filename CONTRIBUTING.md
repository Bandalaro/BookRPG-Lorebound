# Contributing to BookRPG: Lorebound

Thanks for helping. Bug reports, ideas and pull requests are all welcome.

## Ways to help

- **Report a bug:** open an [issue](https://github.com/Bandalaro/BookRPG-Lorebound/issues). Say what you did, what you
  expected and what happened, plus your edition (Python or Rust), app version and AI provider. **Never post an API
  key**, and check a save for personal details before attaching it.
- **Suggest an idea:** open an issue and describe the problem you want solved.
- **Send code or docs:** small fixes can go straight to a pull request. For anything bigger, open an issue first so we
  can agree on the approach before you spend time on it.

## Making a change

1. Fork the repository and create a branch from `main`.
2. Set up the edition you are changing: see [Build from source](README.md#build-from-source).
3. Keep the pull request to one topic, and explain what changed and why.
4. Run the checks below and say in the pull request which ones you ran.

### Rules the code follows

- **Two editions, one behaviour.** Python (`python/rpgtui/`) and Rust (`rust/src/`) are twins, checked against shared
  test vectors in `python/rpgtui/data/`. If you can only do one side, say so and we will sort out the other.
- **Code decides, the AI narrates.** Dice, money, time and saved state are handled by code, never trusted to the model.
- **The player owns the hero.** Nothing may choose the hero's words, feelings or actions.
- **Secrets stay secret.** A character may only use what that character knows.
- **No new dependency** when the standard library or an existing one will do.
- **The Game-Master rules are not open to pull requests.** They are under [LICENSE-RULES.txt](LICENSE-RULES.txt): `skills/`,
  `python/rpgtui/skill/`, `python/rpgtui/prompts/` and the `*.blob` files. Please open an issue with your idea instead.

### Checks

| Changed | Run |
|---|---|
| A Python module | from `python/`: `python -m rpgtui.<group>.<module>` (its built-in self-check, where it has one) |
| Memory or search | from `python/`: `python -m rpgtui.bench_recall` (offline, takes seconds) |
| Rust | from `rust/`: `cargo test` |

Some art checks need the LPC sprite sheets described in the README. You never need a paid API key to contribute.

## Art

LPC art keeps its own licences. If you add or edit art, include its source, authors and licence. We can't accept art
without them.

## Licence of your contribution

Everything open to pull requests is under the [PolyForm Noncommercial License 1.0.0](LICENSE). By submitting a contribution, you agree that:

1. you wrote it, or have the right to submit it under these terms;
2. you keep your copyright;
3. it is available to everyone under the project's licence; and
4. you also give the project owner, Rahul S, a perpetual, worldwide, non-exclusive, royalty-free, irrevocable licence to
   use, change, distribute and sublicense it as part of the project under any terms, **including commercial ones**.

Point 4 lets the owner change the project's licence or give commercial permission later without tracking down every
contributor. If you don't agree with it, please open an issue instead of a pull request.

Third-party art is the exception: it stays under its own licence, and points 3 and 4 do not apply to it.

Confirm this by signing off your commits, which adds a `Signed-off-by` line with your name and email:

```
git commit -s
```

## Review

The owner reviews and merges everything, and may decline a change that doesn't fit the project. Please be kind and
stay on topic.
