#pragma rtGlobals=1		// Use modern global access method.
#include <Global Fit 2>

//==============================================================================
// Complex Voigt fitting function for homodyne SFG intensity spectra
//
// Model:
//
//   chi(omega) = chi_NR + sum_q A_q * V_q(omega)
//   I(omega)   = |chi(omega)|^2
//
// where V_q is the convolution of
//
//   1/(omega_q - omega - i*Gamma_L,q)
//
// with a normalized Gaussian distribution of resonance frequencies.
//
// Coefficient-wave layout:
//
//   w[0] = Re(chi_NR)
//   w[1] = Im(chi_NR)
//
//   For peak q = 0, 1, 2, ...:
//   w[2+4*q] = A_q                 signed real amplitude
//   w[3+4*q] = omega_q             peak center
//   w[4+4*q] = Gamma_L,q           Lorentzian HWHM
//   w[5+4*q] = FWHM_G,q            Gaussian FWHM
//
// Thus, the coefficient wave must contain 2 + 4*Npeak points.
//
// A_q is real and may be positive or negative, corresponding to a 0 or
// 180 degree resonant phase. Gamma_L and FWHM_G must use the same frequency
// units as omega and omega_q (normally cm^-1).
//
// Requires Igor Pro 8 or later because it uses the built-in Faddeeva function.
//==============================================================================


//------------------------------------------------------------------------------
// Return one complex Voigt susceptibility term.
//
// The normalized complex line shape is
//
//   V(omega) = i*sqrt(pi)/(sigma_G*sqrt(2)) * Faddeeva(z)
//
//   z = (omega - omega0 + i*Gamma_L)/(sigma_G*sqrt(2))
//
//   sigma_G = FWHM_G/(2*sqrt(2*ln(2)))
//
// With this normalization:
//
//   limit FWHM_G -> 0:
//   V(omega) = 1/(omega0 - omega - i*Gamma_L)
//
// Therefore A has exactly the same meaning and scale as in the original
// Lorentzian SFG fitting function.
//------------------------------------------------------------------------------
Function/C SFG_ComplexVoigtPeak(amplitude, omega0, gammaL, sigma, omega)
	Variable amplitude
	Variable omega0
	Variable gammaL
	//Variable fwhmG
	Variable sigma
	Variable omega

	Variable sigmaG
	Variable/C z

	// A Voigt width is physically non-negative. abs() also prevents the
	// optimizer from evaluating the Faddeeva function with an invalid sign.
	gammaL = abs(gammaL)
	//fwhmG  = abs(fwhmG)
	sigmaG = abs(sigma)

	// Avoid division by zero and recover the original Lorentzian exactly.
	if (sigma < 1e-12)
		return amplitude/cmplx(omega0-omega, -gammaL)
	endif

	//sigmaG = fwhmG/(2*sqrt(2*ln(2)))
	z = cmplx(omega-omega0, gammaL)/(sigmaG*sqrt(2))

	return amplitude*cmplx(0, sqrt(Pi)/(sigmaG*sqrt(2)))*Faddeeva(z)
End


//------------------------------------------------------------------------------
// Return the total complex susceptibility.
// This helper is useful for reconstructing Re(chi) and Im(chi) after fitting.
//------------------------------------------------------------------------------
Function/C sfg_voigt_chi(w, omega)
	Wave w
	Variable omega

	Variable nCoef = numpnts(w)
	Variable j
	Variable/C chi

	if ((nCoef < 6) || (mod(nCoef-2, 4) != 0))
		return cmplx(NaN, NaN)
	endif

	chi = cmplx(w[0], w[1])

	j = 2
	do
		chi += SFG_ComplexVoigtPeak(w[j], w[j+1], w[j+2], w[j+3], omega)
		j += 4
	while (j < nCoef)

	return chi
End


//------------------------------------------------------------------------------
// Fit function for the measured homodyne SFG intensity.
// Select "sfg_voigt" as the user-defined fit function in Igor or Global Fit 2.
//------------------------------------------------------------------------------
Function sfg_voigt(w, omega) : FitFunc
	Wave w
	Variable omega

	Variable/C chi = sfg_voigt_chi(w, omega)

	return magsqr(chi)
End


//------------------------------------------------------------------------------
// Optional helper: calculate fitted intensity and the reconstructed real and
// imaginary susceptibility on the X points contained in xWave.
//
// Output waves are created/overwritten in the current data folder:
//   SFG_VoigtIntensity
//   SFG_VoigtReal
//   SFG_VoigtImag
//------------------------------------------------------------------------------
Function SFG_MakeVoigtOutputs(w, xWave)
	Wave w
	Wave xWave

	Duplicate/O xWave, SFG_VoigtIntensity
	Duplicate/O xWave, SFG_VoigtReal
	Duplicate/O xWave, SFG_VoigtImag

	SFG_VoigtIntensity = sfg_voigt(w, xWave[p])
	SFG_VoigtReal      = real(sfg_voigt_chi(w, xWave[p]))
	SFG_VoigtImag      = imag(sfg_voigt_chi(w, xWave[p]))
End


//==============================================================================
// Example: two-peak fit
//
// Coefficient order:
// {ReNR, ImNR,
//  A1, center1, Lorentzian_HWHM1, Gaussian_FWHM1,
//  A2, center2, Lorentzian_HWHM2, Gaussian_FWHM2}
//
// Make/O/D/N=10 W_coef
// W_coef = {0.2, 0, 15, 3200, 20, 30, -10, 3400, 15, 40}
//
// It is recommended to constrain all widths to be positive:
//
// Make/O/T/N=4 T_Constraints
// T_Constraints = {"K4 > 0", "K5 > 0", "K8 > 0", "K9 > 0"}
//
// Replace yData and xData with the names of your intensity and frequency waves:
//
// FuncFit/Q sfg_voigt, W_coef, yData /X=xData /C=T_Constraints /D
//
// After fitting, generate intensity, Re(chi), and Im(chi):
//
// SFG_MakeVoigtOutputs(W_coef, xData)
//==============================================================================
