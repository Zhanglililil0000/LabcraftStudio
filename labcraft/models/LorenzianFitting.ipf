 #pragma rtGlobals=1		// Use modern global access method.
#include <Global Fit 2>

//*****************************************************************************************
// This function is for multiple peak fitting of SFG spectra with Lorentzian lineshape, 
// assuming each peak has either zero or 180 degree phase. It is suitable for 
// dielectric surfaces where the substrate phase has no complex refractive index.  

function sfg_lor(w,x) : fitfunc

wave w //coefficient wave for the lorentzian fit
// term 0, 1 are the non resonant
// 2, 5, 8, ... amplitude
// 3, 6, 9, ... peak position
// 4, 7,10,... lorentzian width

variable x //Infrared frequency
variable j = 2, np = (numpnts(w)-2)/3 //np is the number of peaks to be fit
variable/c val // val is a holding variable for the fitting equation

variable/c i = sqrt(-1) // defining the imaginary i

val = w[0] + i*w[1] // the nonresonant wave

do // Loop which collects the peaks into the holding variable val

val += w[j]/(w[j+1]-x-i*w[j+2])
j += 3
while (j < np*3+1)

return magsqr(val) // Returns the calculated fit back to Igor

End

