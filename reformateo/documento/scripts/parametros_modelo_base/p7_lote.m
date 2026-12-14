function p7_lote(lote, outdir)
% P7_LOTE  Las variantes de la prueba P7 sobre el codigo original, en una sola
% sesion de MATLAB (ver p7_caso_autora.m). Actividad 1.1.
%
%   p7_lote('h22', OUTDIR)   22:00 (Tabla IV): c_4 en {0; 10,2} y beta_3 en
%                            {0,1; 1; 10}, a t = 0,1 y 0,2.
%   p7_lote('h14', OUTDIR)   14:00 (Tabla II): c en {0; (4,5; 1,2)} y beta_3
%                            en {0,1; 10}, a t = 0,1.
%
% Compradores de las 22:00: agentes 1, 2, 3, 5 y 6 (beta_3 es el tercero del
% vector); vendedor, el agente 4 (c_4 = 10,2 de la Tabla I). A las 14:00
% compran 3, 4, 5 y 6 (beta_3 es el primero) y venden 1 y 2 (c = 4,5 y 1,2).
    tope = 150;   % s por integracion
    b01 = 0.1;
    switch lote
        case 'h22'
            for tf = [0.1, 0.2]
                s = strrep(sprintf('%g', tf), '.', 'p');
                p7_caso_autora(['h22_c0_b3_0p1_t' s], '22', 0,    [b01 b01 0.1 b01 b01], outdir, tf, 500, tope);
                p7_caso_autora(['h22_c10p2_b3_0p1_t' s], '22', 10.2, [b01 b01 0.1 b01 b01], outdir, tf, 500, tope);
                p7_caso_autora(['h22_c0_b3_1_t' s], '22', 0,    [b01 b01 1 b01 b01], outdir, tf, 500, tope);
                p7_caso_autora(['h22_c0_b3_10_t' s], '22', 0,    [b01 b01 10 b01 b01], outdir, tf, 500, tope);
                p7_caso_autora(['h22_c10p2_b3_10_t' s], '22', 10.2, [b01 b01 10 b01 b01], outdir, tf, 500, tope);
            end
        case 'h14'
            p7_caso_autora('h14_c0_b3_0p1_t0p1', '14', [0 0], [0.1 b01 b01 b01], outdir, 0.1, 500, tope);
            p7_caso_autora('h14_c4p5_1p2_b3_0p1_t0p1', '14', [4.5 1.2], [0.1 b01 b01 b01], outdir, 0.1, 500, tope);
            p7_caso_autora('h14_c0_b3_10_t0p1', '14', [0 0], [10 b01 b01 b01], outdir, 0.1, 500, tope);
        otherwise
            error('lote %s desconocido', lote);
    end
end
