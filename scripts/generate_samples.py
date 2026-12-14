from pathlib import Path
import math,random
random.seed(42)
Path('samples').mkdir(exist_ok=True)
for i,(ext,sep) in enumerate(zip(['csv','tsv','dat','txt'],[',','\t',' ',';'])):
    with open('samples/SFG_%d.'%i+ext,'x') as f:
        if i!=2:
            print('Wavenumber','SSP','PPP',sep=sep,file=f)
        for x in range(2800,3101):
            a=1/(1+((x-2920-i*6)/10)**2)
            print(x,round(a+random.gauss(0,.006),6),round(.3*a+.6/(1+((x-2970)/8)**2),6),sep=sep,file=f)
