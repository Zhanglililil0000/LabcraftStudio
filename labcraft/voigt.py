"""Complex SFG peak kernels for the two bundled Igor procedures."""
import numpy as np


# Weideman rational approximation (1994), upper half-plane only.
# The FFT constructs the polynomial once, independently of the spectrum.
_N = 40
_L = np.sqrt(_N / np.sqrt(2.0))
_t = _L * np.tan(np.arange(1-2*_N, 2*_N) * np.pi / (4*_N))
_f = np.exp(-_t**2) * (_L**2 + _t**2)
_coeff = np.fft.fft(np.fft.fftshift(np.r_[0., _f])).real[_N:0:-1] / (4*_N)


def faddeeva(z):
    d = _L - 1j*z
    return 2*np.polyval(_coeff, (_L+1j*z)/d)/d**2 + 1/(np.sqrt(np.pi)*d)


def sampled(x, center, gamma, sigma):
    # Reproduce Igor's do/while including its last sample. Floating point
    # accumulation can put adjacent x values on different final iterations.
    radius = 2.5*sigma
    step = 2*radius/430
    xi = x-radius-step
    stop = x+radius+step
    total = np.zeros_like(x, dtype=complex)
    norm = np.zeros_like(x)
    active = np.isfinite(x)
    for _ in range(512):
        xi = xi+step
        weight = np.where(active, np.exp(-0.5*((xi-x)/sigma)**2), 0.)
        denom = center-xi-1j*gamma
        if gamma == 0 and np.any(active & (denom == 0)):
            raise ValueError("数值卷积在 Γ = 0 时遇到奇点，请检查参数")
        total += weight/np.where(active, denom, 1.)
        norm += weight
        active &= xi < stop
        if not active.any():
            return np.divide(total, norm, out=np.full_like(total,np.nan), where=norm>0)
    raise ValueError("卷积步长低于当前横坐标的数值精度")


def peak(x, center, gamma, sigma, numerical):
    x = np.asarray(x, dtype=float)
    if sigma < 1e-12:
        return 1/(center-x-1j*gamma)
    if numerical:
        return sampled(x, center, gamma, sigma)
    scale = np.sqrt(2.)*sigma
    return 1j*np.sqrt(np.pi)/scale*faddeeva((x-center+1j*gamma)/scale)
