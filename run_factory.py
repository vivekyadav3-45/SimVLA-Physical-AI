"""Launch SimVLA 6.0 dashboard or run a command-line production order."""
import sys

if __name__ == "__main__":
    from multiprocessing import freeze_support
    freeze_support()
    if len(sys.argv)==1:
        from simvla.factory.dashboard import main
        main()
    else:
        from simvla.factory.runner import cli
        raise SystemExit(cli())
