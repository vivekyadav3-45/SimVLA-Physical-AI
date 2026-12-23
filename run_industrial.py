"""Run the simulation or launch the separate factory dashboard."""
import sys
if __name__ == "__main__":
    if len(sys.argv)>1:
        from simvla.industrial.runner import cli
        raise SystemExit(cli())
    from simvla.industrial.dashboard import main
    main()
