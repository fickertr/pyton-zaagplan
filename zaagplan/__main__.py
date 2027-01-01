def main() -> None:
    try:
        from .gui import main as run_gui
    except ImportError as error:
        raise SystemExit(
            "Tkinter kon niet worden geladen. Installeer op Linux het systeempakket python3-tk "
            "of gebruik de headless CLI via python -m zaagplan.cli."
        ) from error
    run_gui()


if __name__ == "__main__":
    main()
