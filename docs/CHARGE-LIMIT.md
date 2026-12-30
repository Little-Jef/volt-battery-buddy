# Setting a charge limit

**Is your laptop plugged in most of the time?** Then a limit is worth setting. Lithium-ion batteries wear out faster when they're kept full, especially when warm. A limit slows that down, but can't bring back capacity that's already gone.

- **80%** is a good everyday choice.
- **70%** is a little gentler, if you're almost always plugged in.
- **100%** is for when you need the longest time unplugged, such as before a trip.

![The battery page, with limits of 100%, 80% and 70% and a chart of the charge](battery.png)

Click Volt, open **Battery** and pick a limit. Your system asks for your password, because changing it needs admin rights. This uses `pkexec`.

Above the limit, some laptops run on battery while plugged in until they're back down to it. That's normal. If charging ever goes past your limit, Volt tells you.

## Will it work on my laptop?

| Laptop | How | Status |
|---|---|---|
| Dynabook Portege X40-K | The laptop's own firmware setting | Tested, works |
| Laptops with a `charge_control_end_threshold` file (many ThinkPad, ASUS, Dell, Framework, LG, Samsung and System76 models) | The standard Linux way | **Experimental:** not tried on a real one yet |
| Lenovo laptops with writable `charge_types` modes | `Long_Life` or `Standard` firmware mode | **Experimental:** not tried on a real one yet |
| Others | | Volt works, without the limit |

To see if yours has the standard file:

```sh
ls /sys/class/power_supply/BAT*/charge_control_end_threshold
```

On Lenovo laptops, the firmware decides what `Long_Life` does. It may change how fast the battery charges, how full it gets, or both, so Volt can't promise a percentage.

## Keep the limit after a restart

Many laptops forget the limit when they restart. This installs a small service that sets it again at startup and after sleep:

```sh
sudo sh /usr/share/volt-desktop-buddy/install_service.sh 80   # if you installed the .deb
sudo sh ~/.local/share/volt/install_service.sh 80             # if you used install.sh
```

To remove it, run the same command with `remove` instead of `80`. Removing the `.deb` removes it too.

## Dynabook Portege X40-K

This model also needs the `acpi_call` kernel module. On Debian, Ubuntu and Kali that's the `acpi-call-dkms` package, plus the headers for your kernel. The script checks for this exact model, uses only the firmware's battery charge setting, and unloads the module afterwards if it loaded it.
