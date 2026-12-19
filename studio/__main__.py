"""Start either app via python -m studio. Use --open to launch a local browser."""
import argparse
from pathlib import Path
import os
import socket
import time
from threading import Thread
import webbrowser

os.environ.setdefault("OPENBLAS_NUM_THREADS","1")
os.environ.setdefault("OMP_NUM_THREADS","2")
os.environ.setdefault("TOKENIZERS_PARALLELISM","false")


def main():
    from .api import create_app
    from .persistence import DEFAULT_DB
    from .models_engine import LocalModels
    import uvicorn
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port",type=int,default=8735,help="0 asks the OS for an available port")
    parser.add_argument("--db",type=Path,default=DEFAULT_DB)
    parser.add_argument("--open",choices=("travel","desk"))
    parser.add_argument("--no-llm",action="store_true")
    args=parser.parse_args()
    app=create_app(args.db,LocalModels(use_llm=not args.no_llm))
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1",args.port))
        port=sock.getsockname()[1]
        server=uvicorn.Server(uvicorn.Config(app,host="127.0.0.1",port=port,
                                              access_log=False,proxy_headers=False,ws="none"))
        url=f"http://127.0.0.1:{port}/#/{args.open or 'travel'}"
        print("Local AI Studio  |  "+url,flush=True)
        if args.open:
            def launch():
                for _ in range(240):
                    if server.started:
                        webbrowser.open(url)
                        return
                    time.sleep(.25)
            Thread(target=launch,daemon=True).start()
        server.run(sockets=[sock])


if __name__=="__main__":
    main()
