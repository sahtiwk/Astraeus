"""Launch the local UI and optionally the verified bundled model server."""
import argparse
import os
import socket
import subprocess
import sys
import time
import webbrowser

import requests
from pathlib import Path
from src.model_manager import ROOT,manifest,verify,hardware


def wait_for_http(process, url, timeout=60):
    with requests.Session() as session:
        session.trust_env = False
        end = time.monotonic() + timeout
        while time.monotonic() < end and process.poll() is None:
            try:
                if session.get(url, timeout=1, allow_redirects=False).status_code == 200:
                    return
            except requests.RequestException:
                pass
            time.sleep(0.5)
    raise RuntimeError(f'Local service did not become ready at {url}')


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--with-model',action='store_true')
    parser.add_argument('--auto-model',action='store_true')
    parser.add_argument('--model-port',type=int,default=8080);parser.add_argument('--ui-port',type=int,default=8501)
    args=parser.parse_args();children=[];log=None
    for port in (args.ui_port, args.model_port):
        if not 1 <= port <= 65535:
            parser.error('Ports must be between 1 and 65535')
    if args.auto_model:
        spec = manifest()['models']['qwen3-1.7b-q4']
        available = hardware()['available_gib']
        args.with_model = (
            verify(ROOT / 'models' / spec['file'], spec)
            and bool(list((ROOT / 'runtime').rglob('llama-server.exe')))
            and available >= spec['recommended_available_gib']
        )
        if not args.with_model:
            print('Starting core analysis. Optional diagnosis needs a verified model, runtime and 3 GB available RAM.', flush=True)
    if args.with_model and args.model_port == args.ui_port:
        parser.error('The UI and model server need different ports')
    for port in ([args.ui_port, args.model_port] if args.with_model else [args.ui_port]):
        try:
            with socket.socket() as probe:
                probe.bind(('127.0.0.1', port))
        except OSError:
            if args.auto_model and port == args.model_port and port != args.ui_port:
                args.with_model = False
                print(f'Model port {port} is busy. Starting core analysis.', flush=True)
                continue
            raise SystemExit(f'Local port {port} is already in use. Close the existing app or select another port.')
    flags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0
    try:
        if args.with_model:
            config=manifest();spec=config['models']['qwen3-1.7b-q4'];model=ROOT/'models'/spec['file']
            if not verify(model,spec):raise SystemExit('Model missing or checksum mismatch. Run python -m src.model_manager download first.')
            if hardware()['available_gib']<spec['recommended_available_gib']:raise SystemExit('Less than 3 GB available RAM. Close other applications or launch without --with-model.')
            runtimes=list((ROOT/'runtime').rglob('llama-server.exe' if os.name=='nt' else 'llama-server'))
            if not runtimes:raise SystemExit('Local runtime missing. Run python -m src.model_manager runtime, or start your own server.')
            logs=ROOT/'data';logs.mkdir(exist_ok=True)
            log=(logs/'model-server.log').open('a',encoding='utf-8')
            children.append(subprocess.Popen([str(runtimes[0]),'-m',str(model),'--host','127.0.0.1','--port',str(args.model_port),
                '--alias','astraeus-qwen3-1.7b','-c','4096','-t',str(min(4,os.cpu_count() or 1)),'--parallel','1','--reasoning','off'],
                cwd=ROOT,stdin=subprocess.DEVNULL,stdout=log,stderr=log,creationflags=flags))
            try:
                wait_for_http(children[0], f'http://127.0.0.1:{args.model_port}/health')
            except RuntimeError as exc:
                if not args.auto_model:
                    raise SystemExit(f'{exc}. Inspect data/model-server.log or use -CoreOnly.') from exc
                process = children.pop()
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()
                args.with_model = False
                print('Diagnosis startup failed. Starting core analysis; see data/model-server.log.', flush=True)
        env=os.environ.copy()
        env['ASTRAEUS_MODEL_STARTED'] = '1' if args.with_model else '0'
        embedding = ROOT / 'models' / 'embedding'
        if embedding.is_dir():
            env.setdefault('ASTRAEUS_EMBEDDING_MODEL', str(embedding))
        env['ASTRAEUS_LOCAL_ENDPOINT']=f'http://127.0.0.1:{args.model_port}/v1'
        ui=subprocess.Popen([sys.executable,'-m','streamlit','run',str(ROOT/'app.py'),'--server.address=127.0.0.1',f'--server.port={args.ui_port}', '--server.headless=true'],cwd=ROOT,env=env)
        children.append(ui)
        url = f'http://127.0.0.1:{args.ui_port}'
        try:
            wait_for_http(ui, url + '/_stcore/health')
        except RuntimeError as exc:
            raise SystemExit(str(exc)) from exc
        print(f'Astraeus: {url} (Ctrl+C stops this launcher)', flush=True)
        webbrowser.open(url)
        return ui.wait()
    except KeyboardInterrupt:pass
    finally:
        for process in reversed(children):
            if process.poll() is None:
                process.terminate()
                try:process.wait(timeout=10)
                except subprocess.TimeoutExpired:process.kill();process.wait()
        if log:log.close()

if __name__=='__main__':
    raise SystemExit(main())
