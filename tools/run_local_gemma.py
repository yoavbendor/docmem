"""Start the tested local Gemma server. Choose the context size explicitly.

    python tools/run_local_gemma.py cpu --context 4096
    python tools/run_local_gemma.py gpu --context 4096

The context setting limits the input and output the model can process. Choose it for
one's workload; the example reproduces the proof of concept. GPU mode stops the
server if free VRAM drops below 20 GiB or another GPU compute process appears.
"""
import argparse
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(os.environ.get('DOCMEM_LOCAL_LLM_DIR', Path.home() / '.local/share/docmem/local-llm'))
MODEL = ROOT / 'gemma-4-E4B_q4_0-it.gguf'


def gpu_state():
    free = int(subprocess.check_output(
        ['nvidia-smi', '--query-gpu=memory.free', '--format=csv,noheader,nounits'], text=True
    ).strip())
    raw = subprocess.check_output(
        ['nvidia-smi', '--query-compute-apps=pid', '--format=csv,noheader,nounits'], text=True
    )
    return free, {int(x.strip()) for x in raw.splitlines() if x.strip().isdigit()}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('mode', choices=['cpu', 'gpu'])
    ap.add_argument('--context', required=True, type=int, help='maximum model context in tokens')
    args = ap.parse_args()
    if args.context <= 0:
        ap.error('--context must be positive')
    gpu = args.mode == 'gpu'
    python = ROOT / ('.venv-gpu' if gpu else '.venv') / 'bin/python'
    if not python.is_file() or not MODEL.is_file():
        raise SystemExit('Gemma proof-of-concept environment or model is missing')
    env = os.environ.copy()
    if gpu:
        free, users = gpu_state()
        if free < 20480 or users:
            raise SystemExit('GPU server not started: less than 20 GiB free or another compute job is active')
        env['LD_LIBRARY_PATH'] = str(ROOT / 'cuda/lib') + ':' + env.get('LD_LIBRARY_PATH', '')
    else:
        env['CUDA_VISIBLE_DEVICES'] = ''
    cmd = [str(python), '-m', 'llama_cpp.server', '--host', '127.0.0.1',
           '--port', '8002' if gpu else '8001', '--model', str(MODEL),
           '--model_alias', 'gemma4-e4b', '--n_gpu_layers', '-1' if gpu else '0',
           '--n_ctx', str(args.context), '--logits_all', 'false']
    child = subprocess.Popen(cmd, env=env, start_new_session=True)
    try:
        while child.poll() is None:
            if gpu:
                free, users = gpu_state()
                if free < 20480 or (users - {child.pid}):
                    print('Stopping Gemma: GPU free memory or compute activity changed', file=sys.stderr)
                    os.killpg(child.pid, signal.SIGTERM)
                    break
            time.sleep(1)
        return child.wait()
    finally:
        if child.poll() is None:
            os.killpg(child.pid, signal.SIGTERM)
            child.wait()


if __name__ == '__main__':
    raise SystemExit(main())
