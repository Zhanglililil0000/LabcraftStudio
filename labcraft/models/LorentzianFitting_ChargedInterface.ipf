#pragma TextEncoding = "UTF-8"
#pragma rtGlobals=3				// Use modern global access method and strict wave access
#pragma DefaultTab={3,20,4}		// Set default tab width in Igor Pro 9 and later

//*****************************************************************************************
// This function is for multiple peak fitting of SFG spectra with Lorentzian lineshape, 
// assuming each peak has either zero or 180 degree phase. It is suitable for 
// dielectric surfaces where the substrate phase has no complex refractive index.  

function sfg_lor_ChargedInterface(w,x) : fitfunc

wave w //coefficient wave for the lorentzian fit 
// term 0, 1 are the non resonant
// 2, 6, 10, ... amplitude and x3amplitude
// 3, 7, 11, ... peak position
// 4, 8, 12,... lorentzian width
// 5, 9, 13,... phase degree

variable x //Infrared frequency
variable j = 2, np = (numpnts(w)-2)/4 //np is the number of peaks to be fit
variable/c val // val is a holding variable for the fitting equation

variable/c i = sqrt(-1) // defining the imaginary i

val = w[0] + i*w[1] // the nonresonant wave

do // Loop which collects the peaks into the holding variable val

val += exp(i*w[j+3]*pi/180)* w[j]/(w[j+1]-x-i*w[j+2])
j += 4
while (j < np*4+1)

return magsqr(val) // Returns the calculated fit back to Igor

End