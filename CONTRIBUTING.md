# Helping Volt

Thanks for wanting to help! You don't need to write code to make a difference.

## Tell us how he does on your laptop

This is the most useful thing you can do. Volt was made on one laptop, so every other model and desktop is a guess until someone tries it. [Fill in a laptop report](https://github.com/Little-Jef/volt-battery-buddy/issues/new?template=laptop-report.yml), even if everything worked.

The form asks for Volt's diagnostics, which only read information and change nothing:

```sh
volt-battery-diagnose                                     # if you installed the .deb or used pipx
python3 ~/.local/share/volt/battery_limit.py diagnose     # if you used install.sh
python3 battery_limit.py diagnose                         # from a checkout
```

They list your laptop model, Linux version, desktop and battery readings. They leave out serial numbers and your name.

## Report a bug or suggest something

[Open an issue](https://github.com/Little-Jef/volt-battery-buddy/issues/new/choose) and pick the form that fits. For a bigger change, please open an issue before writing the code, so we can agree on it first.

## Change the code

Run Volt from a checkout, after quitting any other copy of him:

```sh
sh start.sh
```

Run the tests before you send a pull request. They use a pretend desktop and battery, so they never touch your real one:

```sh
python3 -m unittest discover tests
```

The [README](README.md#for-developers) lists what each file does. A few things to keep in mind:

- **Battery and firmware code needs extra care.** Say which laptop you tested a change on, and add a test with made-up battery files, like the ones in `tests/test_limit.py`.
- **Volt stays private.** He never connects to the internet or reads what's in your windows.
- **Volt stays light.** He runs all day, on battery too, so avoid work that repeats when nothing has changed.
- **He uses only Python and PyQt6,** so he's easy to install.

## A good first change: a new outfit

1. In `outfits.py`, write a function that draws it, like `draw_party_hat`, and add its name in `draw_headwear`.
2. Add it to `OUTFITS` in `panel.py`, so people can choose it.
3. Add it to `order` in `next_outfit` in `buddy.py`, so it's in the right-click menu's rotation.
4. For a holiday outfit, add its dates to `for_today` in `outfits.py`, and what he says to `FESTIVE` in `buddy.py`.

Please include a picture of him wearing it in your pull request.

By contributing, you agree to share your work under the project's [MIT license](LICENSE).
