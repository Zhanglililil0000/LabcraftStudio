#pragma rtGlobals=1				// Use modern global access method

Function sfg_voigt_int_MultiPeak(w, x) : fitfunc
    wave w       // coefficient wave for fitting
    variable x   // IR frequency

    // term 0,1 are the non resonance
    // 2, 6, ... are the amplitudes
    // 3, 7, ... are the peak positions
    // 4, 8, ... are the Lorentzian widths (Gamma)
    // 5, 9, ... are the Gaussian widths (sigma)
    variable num_params = numpnts(w)
    variable np = (num_params - 2) / 4 

    variable/c i = sqrt(-1)
    variable/c total_chi = 0
    variable/c val_k
    variable k, offset
    
    variable amp, pos, gam, fwhmG, sigma
    variable N, deltax, dx, xi, xj, ga, sga
    
    //Variable dx_fixed = 0.04

    // 遍历每一个峰
    for (k = 0; k < np; k += 1)
        offset = 2 + k * 4  // every 4 parameters for 1 resonance peak
        
        amp = w[offset + 0] //
        pos = w[offset + 1]  //
        gam = abs(w[offset + 2])  //
        sigma = abs(w[offset + 3])  //
        
        //sigma = FWHMG / (2 * sqrt(2 * ln(2)))
        
        if (sigma < 1e-12)
             //当高斯宽度趋近于 0 时，退化为纯洛伦兹峰，免去 430 次循环
            val_k = amp / (pos - x - i * gam)
        else 
            N = 430 // 数值卷积采样设置
            deltax = 2.5 * sigma
            dx = 2 * deltax / N
            xi = x - deltax - dx
            sga = 0
            val_k = 0
        
        // 1. 为当前峰单独计算 deltax (覆盖 4 倍 sigma)
        //deltax = 4.0 * sigma
        // 2. 根据 deltax 和固定步长 dx_fixed 向上取整计算当前峰需要的 N
        // 确保无论 deltax 怎么变，格点间距 dx_fixed 永远保持恒定不变！
        //Variable N_points = ceil(2 * deltax / dx_fixed)
        //dx = 2 * deltax / N_points  // 实际微调后的 dx 非常接近 dx_fixed
        //xi = x - deltax - dx
        //sga = 0
        //val_k = 0
            do
                xi += dx
                xj = xi - x
                ga = 1 / (sqrt(2 * pi) * sigma) * exp(-xj^2 / (2 * sigma^2))
                sga += ga
                val_k += (amp / (-xi + pos - i * gam)) * ga
            while (xi < x + deltax + dx)
        
            val_k /= sga
        endif
        
        total_chi += val_k
    endfor

    // 叠加非谐振背景
    total_chi += w[0] + i * w[1]

    return magsqr(total_chi)
End

//------------------------------------------------------------------------------
// 1. 辅助函数：计算总复极化率 chi
//------------------------------------------------------------------------------
Function/C sfg_voigt_int_chi(w, x)
    Wave w       // 拟合系数波形 Wave
    Variable x   // 红外频率
    
    Variable num_params = numpnts(w)
    Variable np = (num_params - 2) / 4 
    Variable/C i = sqrt(-1)
    Variable/C total_chi = 0
    Variable/C val_k
    Variable k, offset
    
    // 遍历每一个峰
    for (k = 0; k < np; k += 1)
        offset = 2 + k * 4  
        
        Variable amp = w[offset + 0] 
        Variable pos = w[offset + 1]  
        Variable gam = w[offset + 2]  
        variable sigma = abs(w[offset + 3])
        //variable sigma = FWHMG / (2 * sqrt(2 * ln(2)))  
        
        // 防除零保护
        sigma = abs(sigma)
        if (sigma < 1e-12)
            val_k = amp / (pos - x - i * gam)
        else
            // 数值卷积采样设置
            Variable N = 430
            Variable deltax = 2.5 * sigma
            Variable dx = 2 * deltax / N
            Variable xi = x - deltax - dx
            Variable xj, ga, sga = 0
            
            val_k = 0
            do
                xi += dx
                xj = xi - x
                ga = 1 / (sqrt(2 * pi) * sigma) * exp(-xj^2 / (2 * sigma^2))
                sga += ga
                val_k += (amp / (-xi + pos - i * gam)) * ga
            while (xi < x + deltax + dx)
            
            val_k /= sga
        endif
        
        total_chi += val_k
    endfor
    
    // 叠加非谐振背景
    total_chi += w[0] + i * w[1]
    
    Return total_chi
End

//------------------------------------------------------------------------------
// 2. 导出函数：根据输入的频率 Wave 生成 Intensity, Real, Imag 3 个 Wave
//------------------------------------------------------------------------------
Function SFG_MakeVoigtOutputs_Int(w, xWave)
    Wave w          // 拟合得到参数波形
    Wave xWave      // 已有的光谱频率 Wave
    
    // 创建/覆盖 3 个输出 Wave
    Duplicate/O xWave, SFG_VoigtInt_Intensity
    Duplicate/O xWave, SFG_VoigtInt_Real
    Duplicate/O xWave, SFG_VoigtInt_Imag
    
    // 批量计算强度、实部和虚部
    SFG_VoigtInt_Intensity = sfg_voigt_int_MultiPeak(w, xWave[p])
    SFG_VoigtInt_Real      = real(sfg_voigt_int_chi(w, xWave[p]))
    SFG_VoigtInt_Imag      = imag(sfg_voigt_int_chi(w, xWave[p]))
    
    Print "Complete! Wave: SFG_VoigtInt_Intensity, SFG_VoigtInt_Real, SFG_VoigtInt_Imag"
End