function p7_caso_autora(tag, hora, c_vend, etha, outdir, t_fin, n_points, tope_s)
% P7_CASO_AUTORA  El caso de seis prosumidores de Chacon et al. con el codigo
% ORIGINAL (Documentos/copy/JoinFinal.m), con el costo fijo c_j en la
% cobertura del costo (ec. 16) y beta por comprador. Prueba P7 (T6 de
% reformateo/documento/revision_tesis_2026-10-24/auditoria_modelo_original.md;
% hallazgos N6 y H-88). Actividad 1.1.
%
%   p7_caso_autora(TAG, HORA, C_VEND, ETHA, OUTDIR)
%   p7_caso_autora(TAG, HORA, C_VEND, ETHA, OUTDIR, T_FIN, N_POINTS)
%
%   HORA     '22' (Tabla IV) o '14' (Tabla II) del documento extenso.
%   C_VEND   costo fijo de cada vendedor de la hora (1,J), en las unidades del
%            modelo base; [] = ceros (lo que hace el codigo original).
%   ETHA     beta de cada comprador de la hora (1,I); [] = 0,1 (JoinFinal.m).
%   OUTDIR   carpeta de salida (la de esta revision).
%
% Que es. Una COPIA de validacion_convergencia/matlab/run_caso.m (a su vez
% copia de JoinFinal.m) con estos cambios, y ninguno mas:
%   * las entradas de la hora se arman aqui con los literales publicados
%     (caso_publicado_chacon.py: Glim y Dopt de las Tablas II y IV, la
%     clasificacion de JoinFinal.m:50-59, a y b de JoinFinal.m:40-43 con el
%     factor 6,0865), en lugar de leer el Excel 8pp, que no esta en copy/;
%   * el costo de la cobertura (ec. 16), Costos(j) = VelGPC*gamma(j)*(a S^2 +
%     b S - re) + 1000 en JoinFinal.m:222, pasa a a S^2 + b S + c_j - re. Con
%     c_j = 0 es identico al original;
%   * la salida va a OUTDIR.
% La dinamica (replicadores, gradientes, filtros, VelGPC, VelGrad, velWi,
% VelRD, bgrande, 0,08 y 10, los +1000), las condiciones iniciales, ode15s y
% RelTol = AbsTol = 1e-6 son las de JoinFinal.m, sin tocar.

    if nargin < 6 || isempty(t_fin); t_fin = 0.01; end
    if nargin < 7 || isempty(n_points); n_points = 500; end
    % Tope de reloj por integracion (s): una OutputFcn detiene ode15s y la
    % corrida queda marcada «cortada» con el t alcanzado. No cambia la
    % dinamica; solo evita una integracion sin fin (tabla de CLAUDE.md).
    if nargin < 8 || isempty(tope_s); tope_s = Inf; end
    SCALE = 6.0865;
    a_all = SCALE * [4*0.089, 0.069, 0, 0, 0, 0];
    b_all = SCALE * [3.93*52, 32, 47, 37, 0, 0];
    switch hora
        case '22'
            Glim = [2.844, 0.770, 0.0, 1.760, 0.0, 0.0];
            Dopt = [3.421, 1.295, 0.534, 0.379, 0.262, 0.208];
        case '14'
            Glim = [2.844, 3.738, 0.539, 0.624, 0.0, 0.0];
            Dopt = [1.183, 0.516, 0.56, 3.467, 0.259, 0.114];
        otherwise
            error('hora %s desconocida', hora);
    end
    r = Glim ./ Dopt;
    cb = r <= 1; cs = r >= 1;
    Di = Dopt(cb) - Glim(cb);
    Gj = Glim(cs) - Dopt(cs);
    a = a_all(cs); b = b_all(cs);
    if isempty(c_vend); c = zeros(1, numel(Gj)); else; c = c_vend(:)'; end
    if isempty(etha); etha = 0.1*ones(1, numel(Di)); else; etha = etha(:)'; end
    if numel(c) ~= numel(Gj); error('c_vend debe tener %d entradas', numel(Gj)); end
    if numel(etha) ~= numel(Di); error('etha debe tener %d entradas', numel(Di)); end
    Pgs = 1250; Pgb = 114;
    tau = 0.001; tau3 = 0.01;           % JoinFinal.m:132-133

    consumidores = length(Di); consumer = 1:consumidores;
    generadores = length(Gj); generator = 1:generadores;
    fprintf('p7: tag=%s hora=%s | J=%d I=%d | compradores=%s vendedores=%s\n', ...
        tag, hora, generadores, consumidores, mat2str(find(cb)), mat2str(find(cs)));
    fprintf('    Gj=%s Di=%s a=%s b=%s c=%s etha=%s\n', mat2str(Gj,6), ...
        mat2str(Di,6), mat2str(a,6), mat2str(b,6), mat2str(c,6), mat2str(etha,6));

    % Condiciones iniciales (JoinFinal.m:76-125, intactas)
    if sum(Gj) > sum(Di)
        simplex = sum(Di);
        Xo = arrayfun(@(i) Di(i) / generadores, 1:consumidores, 'UniformOutput', false);
        Xo = repmat(Xo, generadores, 1); Xo = cell2mat(Xo); Xo = Xo(:)';
    else
        simplex = sum(Gj);
        Xo = arrayfun(@(j) Gj(j) / consumidores, 1:generadores, 'UniformOutput', false);
        Xo = repmat(Xo, consumidores, 1); Xo = cell2mat(Xo); Xo = Xo'; Xo = Xo(:)';
    end
    Xo2 = 0.1 * ones(1, generadores + consumidores);
    Xoo = [Xo, Xo2];
    simple = Pgs * consumidores;
    pii0 = arrayfun(@(i) simple / (consumidores + 1), 0:consumidores);
    pii1 = 0.1*ones(1, generadores);
    pii00 = [pii0, pii1];
    x0_filtros = ones(generadores + consumidores, 1);
    pii_filtros = ones(1, generadores);
    x0_combinedC = [pii00, pii_filtros];
    x0_combinedG = [Xoo'; x0_filtros];
    CI = [x0_combinedC, x0_combinedG'];

    t_eval = linspace(0, t_fin, n_points);
    reloj = tic;
    options = odeset('RelTol',1e-6, 'AbsTol',1e-6, ...
        'OutputFcn', @(tt, yy, flag) toc(reloj) > tope_s);
    tic;
    [x, y] = ode15s(@(t, u) join(t, u, consumidores, generator, consumer, etha, ...
        simple, a, b, c, simplex, Di, Gj, generadores, tau, tau3, x0_combinedC, ...
        Pgs, Pgb), t_eval, CI, options);
    seg = toc;
    t_alcanzado = x(end);
    cortada = t_alcanzado < t_fin * (1 - 1e-12);
    causa = 'completa';
    if cortada && seg >= tope_s
        causa = 'tope de reloj';
    elseif cortada
        causa = 'ode15s se detuvo sin llegar a t_fin (tolerancias; H-51: no se aflojan)';
    end
    if cortada
        fprintf('    NO LLEGA: %s, en t = %.6g de %.6g\n', causa, t_alcanzado, t_fin);
    end

    pi_traj = y(:, 1:consumidores);
    idxP0 = length(x0_combinedC);
    P_traj = y(:, idxP0+1 : idxP0 + generadores*consumidores);
    Pfin = reshape(P_traj(end, :), [generadores, consumidores]);
    q = sum(Pfin, 1);
    pfin = pi_traj(end, :);
    ingreso = sum(Pfin .* pfin, 2)';
    costo = a .* sum(Pfin, 2)'.^2 + b .* sum(Pfin, 2)' + c;
    if ~exist(outdir, 'dir'); mkdir(outdir); end
    M = [x, pi_traj, P_traj];
    names = {'t'};
    for i = 1:consumidores; names{end+1} = sprintf('pi_%d', i); end %#ok<AGROW>
    for i = 1:consumidores
        for j = 1:generadores; names{end+1} = sprintf('P_%d_%d', j, i); end %#ok<AGROW>
    end
    writetable(array2table(M, 'VariableNames', names), ...
        fullfile(outdir, sprintf('matlab_%s_traj.csv', tag)));
    fid = fopen(fullfile(outdir, sprintf('matlab_%s_meta.txt', tag)), 'w');
    fprintf(fid, ['tag=%s\nhora=%s\ncompradores=%s\nvendedores=%s\nc=%s\netha=%s\n' ...
        't_fin=%.6g\nt_alcanzado=%.6g\ncortada=%d\ncausa=%s\ntope_s=%g\nn_points=%d\nn_t=%d\nseg=%.3f\npi_final=%s\nq_final=%s\n' ...
        'E_final=%.10f\ningreso_vendedores=%s\ncosto_vendedores=%s\n' ...
        'dpi_ultimo_decimo=%s\nmatlab=%s\n'], ...
        tag, hora, mat2str(find(cb)), mat2str(find(cs)), mat2str(c, 10), ...
        mat2str(etha, 10), t_fin, t_alcanzado, cortada, causa, tope_s, n_points, numel(x), seg, mat2str(pfin, 10), ...
        mat2str(q, 10), sum(q), mat2str(ingreso, 10), mat2str(costo, 10), ...
        mat2str(pi_traj(end,:) - pi_traj(round(0.9*numel(x)),:), 6), version);
    fclose(fid);
    fprintf('    seg=%.2f n_t=%d pi_final=%s q_final=%s E=%.6f\n', seg, numel(x), ...
        mat2str(pfin, 8), mat2str(q, 6), sum(q));
    fprintf('    ingreso=%s costo=%s\n', mat2str(ingreso, 8), mat2str(costo, 8));
end

function resultado = join(t, X, consumidores, generator, consumer, etha, simple, a, b, c, simplex, Di, Gj, generadores, tau, tau3, x0_combinedC, Pgs, Pgb)
    x = X(1:length(x0_combinedC));
    y = X(length(x0_combinedC)+1:end);
    PijSol = y(1:generadores*consumidores);
    Pij = reshape(PijSol, [generadores, consumidores]);
    piiSol = X(1:consumidores);
    WI = 0.08*ReplicadorWiSol2(t, x, Pij, consumidores, generator, consumer, etha, simple, a, b, c, tau3, Pgs, Pgb);
    WJ = 10*ReplicadorWjSol2(t, y, a, b, piiSol, simplex, generadores, consumidores, generator, consumer, Di, Gj, tau, Pgs, Pgb);
    resultado = [WI; WJ];
end

function tod = ReplicadorWiSol2(t, x, Pij, consumidores, generator, consumer, etha, simple, a, b, c, tau, Pgs, Pgb) %#ok<INUSL>
    VelGPC = 1e5;
    velWi = 0.1;
    pii = x(1:consumidores + 1);
    gamma = x(consumidores + 2:consumidores + 1 + length(generator));
    y_filtered = x(consumidores + 2 + length(generator):end);
    matriz = ones(consumidores, consumidores) - eye(consumidores);
    compe = etha * matriz;
    trestris = arrayfun(@(i) sum(y_filtered.*Pij(:, i)), consumer);
    sumj = arrayfun(@(i) sum(Pij(:, i)), consumer);
    pagos = arrayfun(@(i) -Pgb*sum(Pij(:, i))*(1/(pii(i)+1)), consumer);
    dwi = arrayfun(@(i) (pagos(i) - compe(i) * sumj(i)) + trestris(i), consumer);
    dwi = [dwi, 1*(simple - pii(end))];
    fitness = dwi;
    pii2 = arrayfun(@(i) (Pgs - pii(i)) * (-Pgb + pii(i)), 1:consumidores);
    pii2 = [pii2, pii(end)];
    fitnessAvarage = sum(pii2 .* fitness) / sum(pii2);
    dwip2 = arrayfun(@(i) pii2(i) * velWi * (fitness(i) - fitnessAvarage), 1:consumidores + 1);
    re = sum(Pij.*pii(1:consumidores)', 2);
    % Unico cambio de logica: + c(j) en el costo de la cobertura (ec. 16).
    Costos = arrayfun(@(j) VelGPC * gamma(j) * (a(j) * (sum(Pij(j, :))^2) + b(j) * sum(Pij(j, :)) + c(j) - re(j)) + 1000, generator);
    Costos = Costos(:);
    d_filtered = (Costos - y_filtered)/tau;
    d_filtered = d_filtered(:);
    tod = [dwip2(:); Costos; d_filtered];
end

function totales = ReplicadorWjSol2(t, y, a, b, pii, simplex, generadores, consumidores, generator, consumer, Di, Gj, tau, Pgs, Pgb) %#ok<INUSD,INUSL>
    VelGrad = 1e6;
    bgrande = 1e6;
    VelRD = 0.1;
    total_Pij = generadores * consumidores;
    Pij = y(1:total_Pij);
    Pij = reshape(Pij, [generadores, consumidores]);
    lamdaub = y(total_Pij + 1 : total_Pij + generadores);
    betaub = y(total_Pij + generadores + 1 : total_Pij + generadores + consumidores);
    lamdaub_filt = y(total_Pij + generadores + consumidores + 1 : total_Pij + 2*generadores + consumidores);
    betaub_filt = y(total_Pij + 2*generadores + consumidores + 1 : total_Pij + 2*generadores + 2*consumidores);
    H = arrayfun(@(j) 2 * a(j) * sum(Pij(j, :)) + b(j), generator);
    R = arrayfun(@(i) pii(i), consumer);
    dPji = arrayfun(@(j, i) R(i) - H(j) - lamdaub_filt(j) - betaub_filt(i) + bgrande, ...
        repmat((1:generadores)', 1, consumidores), repmat(1:consumidores, generadores, 1));
    dPjimean = sum(sum(Pij .* dPji)) / simplex;
    dPij = Pij .* VelRD .* (dPji - dPjimean);
    Gbetaub = arrayfun(@(i) VelGrad * betaub(i) * (sum(Pij(:, i)) - Di(i)) + 1000, consumer);
    Gbetaub = Gbetaub(:);
    Glamdaub = arrayfun(@(j) VelGrad * lamdaub(j) * (sum(Pij(j, :)) - Gj(j)) + 1000, generator);
    Glamdaub = Glamdaub(:);
    dGlamdaub_filt = (Glamdaub - lamdaub_filt) / tau;
    dGbetaub_filt = (Gbetaub - betaub_filt) / tau;
    totales = [dPij(:); Glamdaub; Gbetaub; dGlamdaub_filt; dGbetaub_filt];
end
