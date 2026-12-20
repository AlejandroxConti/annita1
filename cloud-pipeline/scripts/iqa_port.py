# Port of the board's image-quality code (firmware/m7-integration/src/main.c: extract_luminance_green,
# compute_laplacian_variance, compute_mean_stddev, run_image_quality_assessment) to numpy.
# Validate against a board log:  python iqa_port.py validate LOG_PLACA
import os, re, sys
import numpy as np

def luma_from_rgb565(W):
    """W: (N, h, w) uint16 RGB565. The board uses only the 6-bit green channel, shifted left by 2."""
    return (((W.astype(np.int32) >> 5) & 0x3F) << 2).astype(np.float64)

def iqa(luma):
    """luma: (N, h, w) float64 in 0..252. Returns sharpness, contrast (std), mean and quality, each (N,)."""
    c = luma[:, 1:-1, 1:-1]
    lap = luma[:, :-2, 1:-1] + luma[:, 2:, 1:-1] + luma[:, 1:-1, :-2] + luma[:, 1:-1, 2:] - 4 * c
    sharp = (lap ** 2).mean((1, 2)) - lap.mean((1, 2)) ** 2
    mean = luma.mean((1, 2))
    std = np.sqrt(np.maximum((luma ** 2).mean((1, 2)) - mean ** 2, 0.0))
    quality = 0.6 * np.minimum(sharp / 5.0, 100.0) + 0.4 * np.minimum(std, 100.0)
    return sharp, std, mean, quality

if __name__ == '__main__' and len(sys.argv) == 3 and sys.argv[1] == 'validate':
    D = os.path.expanduser('~/vffe-sdtest/cloud64')
    W = np.load(D + '/board_val.npz')['W']
    sharp, std, mean, qual = iqa(luma_from_rgb565(W[:, ::-1, ::-1]))
    rows = []
    for line in open(sys.argv[2], errors='replace'):
        m = re.search(r'IQA OK: sharpness=([\d.]+) contrast=([\d.]+) mean=([\d.]+) quality=([\d.]+)', line)
        if m: rows.append([float(x) for x in m.groups()])
    B = np.array(rows)
    print('R: IQA en el log: %d lineas, imagenes en board_val: %d' % (len(B), len(W)))
    if len(B) != len(W): sys.exit('R: ABORTO: cantidades distintas')
    P = np.stack([sharp, std, mean, qual], 1)
    # the board prints with truncation to 2 decimals, so allow one unit in the last place
    ok = np.abs(P - B) <= 0.0101
    for j, name in enumerate(('sharpness', 'contrast', 'mean', 'quality')):
        print('R: %-9s coincide en %d de %d | diferencia maxima %.4f' % (name, ok[:, j].sum(), len(B), np.abs(P[:, j] - B[:, j]).max()))
    print('R: las cuatro magnitudes coinciden en %d de %d imagenes' % (ok.all(1).sum(), len(B)))
