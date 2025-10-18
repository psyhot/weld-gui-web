import numpy as np

def _length(p1, p2):
    return np.hypot(*(p2 - p1))

def section_props(nodes, elems, t):
    nodes = np.array(nodes, dtype=float)
    Ix = Iy = 0.0
    L_tot = 0.0
    for (i1, i2) in elems:
        p1, p2 = nodes[i1], nodes[i2]
        L = _length(p1, p2)
        L_tot += L
        xm, ym = (p1 + p2) / 2.0
        Ix += t * (ym**2) * L
        Iy += t * (xm**2) * L
    J = Ix + Iy
    return L_tot, Ix, Iy, J

def weld_stress(nodes, elems, loads, a_leg, FEXX):
    Fx, Fy, Fz, Mx, My, Mz = loads
    nodes = np.array(nodes, dtype=float)
    t = 0.707 * a_leg

    L_tot, Ix, Iy, J = section_props(nodes, elems, t)
    if L_tot <= 0:
        raise ValueError("Total weld length is zero. Check elements.")
    A = t * L_tot
    eps = 1e-9
    Ix = max(Ix, eps); Iy = max(Iy, eps); J = max(J, eps)

    tau_x0 = Fx / (t * L_tot)
    tau_y0 = Fy / (t * L_tot)
    sigma_z0 = Fz / A

    Mx_t = Mx / Ix
    My_t = My / Iy
    Mz_t = Mz / J

    res = []
    for (x, y) in nodes:
        tau_x = tau_x0 - Mz_t * y
        tau_y = tau_y0 + Mz_t * x
        sigma_z = sigma_z0 + Mx_t * y + My_t * x
        f_w = float(np.sqrt(tau_x**2 + tau_y**2 + sigma_z**2))
        res.append([x, y, tau_x, tau_y, sigma_z, f_w])
    res = np.array(res, dtype=float)

    phi, omega = 0.75, 2.0
    allow_LRFD = 0.6 * FEXX * phi
    allow_ASD  = 0.6 * FEXX / omega
    return {
        "t": t, "A": A, "L_total": L_tot,
        "Ix": Ix, "Iy": Iy, "J": J,
        "node_results": res, "fmax": float(np.max(res[:, -1])),
        "allow_LRFD": allow_LRFD, "allow_ASD": allow_ASD
    }