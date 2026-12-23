"""Application entry point."""

import sys

from taximeter.app import PriceCalculatorApp


def main() -> None:
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                "Einsda.3DPrintTaximeter.TransparentIcon.v2"
            )
        except (AttributeError, OSError):
            pass
    PriceCalculatorApp().mainloop()


if __name__ == "__main__":
    main()
