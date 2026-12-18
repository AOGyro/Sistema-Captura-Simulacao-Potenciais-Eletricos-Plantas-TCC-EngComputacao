"""Gera os modelos 3D (.step) simples dos footprints cujo modelo nao existe na
biblioteca 3D do KiCad 10: jack PJ-320D, USB-C HRO TYPE-C-31-M-12, B0305S
(SIP-4 tipo TRACO TME) e botao XKB TS-1187A. As dimensoes seguem o contorno
(F.Fab) e as ilhas de cada footprint (mm). No footprint o y cresce para baixo;
no modelo o y cresce para cima, por isso o y e invertido aqui.
Uso: python gera_modelos.py   (gera os .step nesta pasta)
"""
import math
import os

AQUI = os.path.dirname(os.path.abspath(__file__))
PRETO = (0.08, 0.08, 0.09)
CINZA = (0.30, 0.30, 0.33)
PRATA = (0.80, 0.80, 0.82)
OURO = (0.85, 0.70, 0.30)


class Modelo:
    def __init__(self, nome):
        self.nome = nome
        self.solidos = []  # (pts, faces, cor)

    # ---- primitivas (coordenadas do footprint) ----
    def box(self, x0, x1, y0, y1, z0, z1, cor):
        ya, yb = sorted((-y0, -y1))
        xa, xb = sorted((x0, x1))
        za, zb = sorted((z0, z1))
        pts = [(xa, ya, za), (xb, ya, za), (xb, yb, za), (xa, yb, za),
               (xa, ya, zb), (xb, ya, zb), (xb, yb, zb), (xa, yb, zb)]
        faces = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (2, 3, 7, 6), (3, 0, 4, 7), (1, 2, 6, 5)]
        self.solidos.append((pts, faces, cor))

    def _cil(self, eixo, a0, a1, c1, c2, r, cor, n=28):
        pts = []
        for a in (a0, a1):
            for k in range(n):
                u = c1 + r * math.cos(2 * math.pi * k / n)
                v = c2 + r * math.sin(2 * math.pi * k / n)
                pts.append((a, u, v) if eixo == "x" else (u, v, a))
        faces = [(k, (k + 1) % n, n + (k + 1) % n, n + k) for k in range(n)]
        faces.append(tuple(range(n - 1, -1, -1)))
        faces.append(tuple(range(n, 2 * n)))
        self.solidos.append((pts, faces, cor))

    def cyl_z(self, cx, cy, z0, z1, r, cor):
        self._cil("z", z0, z1, cx, -cy, r, cor)

    def cyl_x(self, x0, x1, cy, cz, r, cor):
        self._cil("x", x0, x1, -cy, cz, r, cor)

    # ---- escrita STEP (AP214 com cores) ----
    def salva(self):
        L = []

        def add(s):
            L.append(s)
            return len(L)

        def pt(p):
            return add(f"CARTESIAN_POINT('',({p[0]:.6f},{p[1]:.6f},{p[2]:.6f}))")

        def dr(d):
            return add(f"DIRECTION('',({d[0]:.8f},{d[1]:.8f},{d[2]:.8f}))")

        un_l = add("(LENGTH_UNIT() NAMED_UNIT(*) SI_UNIT(.MILLI.,.METRE.))")
        un_a = add("(NAMED_UNIT(*) PLANE_ANGLE_UNIT() SI_UNIT($,.RADIAN.))")
        un_s = add("(NAMED_UNIT(*) SI_UNIT($,.STERADIAN.) SOLID_ANGLE_UNIT())")
        un_u = add(f"UNCERTAINTY_MEASURE_WITH_UNIT(LENGTH_MEASURE(1.E-07),#{un_l},'distance_accuracy_value','')")
        ctx = add(f"(GEOMETRIC_REPRESENTATION_CONTEXT(3) GLOBAL_UNCERTAINTY_ASSIGNED_CONTEXT((#{un_u})) "
                  f"GLOBAL_UNIT_ASSIGNED_CONTEXT((#{un_l},#{un_a},#{un_s})) REPRESENTATION_CONTEXT('',''))")
        apc = add("APPLICATION_CONTEXT('automotive design')")
        add(f"APPLICATION_PROTOCOL_DEFINITION('international standard','automotive_design',2000,#{apc})")
        pc = add(f"PRODUCT_CONTEXT('',#{apc},'mechanical')")
        prod = add(f"PRODUCT('{self.nome}','{self.nome}','',(#{pc}))")
        pdf = add(f"PRODUCT_DEFINITION_FORMATION_WITH_SPECIFIED_SOURCE('','',#{prod},.NOT_KNOWN.)")
        pdc = add(f"PRODUCT_DEFINITION_CONTEXT('part definition',#{apc},'design')")
        pd = add(f"PRODUCT_DEFINITION('design','',#{pdf},#{pdc})")
        pds = add(f"PRODUCT_DEFINITION_SHAPE('','',#{pd})")
        o = pt((0, 0, 0))
        axis0 = add(f"AXIS2_PLACEMENT_3D('',#{o},#{dr((0, 0, 1))},#{dr((1, 0, 0))})")

        brep_ids, styled = [], []
        for pts, faces, cor in self.solidos:
            # sentido: volume assinado deve ser positivo (faces para fora)
            vol = 0.0
            for f in faces:
                for i in range(1, len(f) - 1):
                    a, b, c = pts[f[0]], pts[f[i]], pts[f[i + 1]]
                    vol += (a[0] * (b[1] * c[2] - b[2] * c[1]) - a[1] * (b[0] * c[2] - b[2] * c[0])
                            + a[2] * (b[0] * c[1] - b[1] * c[0])) / 6.0
            if vol < 0:
                faces = [tuple(reversed(f)) for f in faces]
            vid = {}
            for i, p in enumerate(pts):
                vid[i] = add(f"VERTEX_POINT('',#{pt(p)})")
            arestas = {}

            def aresta(i, j):
                if (i, j) in arestas:
                    return arestas[(i, j)], True
                if (j, i) in arestas:
                    return arestas[(j, i)], False
                a, b = pts[i], pts[j]
                d = [b[k] - a[k] for k in range(3)]
                n = math.sqrt(sum(x * x for x in d))
                d = [x / n for x in d]
                pa = pt(a)
                vec = add("VECTOR('',#%d,1.)" % dr(d))
                ln = add("LINE('',#%d,#%d)" % (pa, vec))
                e = add(f"EDGE_CURVE('',#{vid[i]},#{vid[j]},#{ln},.T.)")
                arestas[(i, j)] = e
                return e, True

            fids = []
            for f in faces:
                oe = []
                for k in range(len(f)):
                    e, fwd = aresta(f[k], f[(k + 1) % len(f)])
                    oe.append(add(f"ORIENTED_EDGE('',*,*,#{e},{'.T.' if fwd else '.F.'})"))
                loop = add(f"EDGE_LOOP('',({','.join('#%d' % x for x in oe)}))")
                bound = add(f"FACE_OUTER_BOUND('',#{loop},.T.)")
                # normal por Newell
                nx = ny = nz = 0.0
                for k in range(len(f)):
                    a, b = pts[f[k]], pts[f[(k + 1) % len(f)]]
                    nx += (a[1] - b[1]) * (a[2] + b[2])
                    ny += (a[2] - b[2]) * (a[0] + b[0])
                    nz += (a[0] - b[0]) * (a[1] + b[1])
                m = math.sqrt(nx * nx + ny * ny + nz * nz)
                nrm = (nx / m, ny / m, nz / m)
                p0, p1 = pts[f[0]], pts[f[1]]
                xr = [p1[i] - p0[i] for i in range(3)]
                mx = math.sqrt(sum(x * x for x in xr))
                xr = [x / mx for x in xr]
                ax = add(f"AXIS2_PLACEMENT_3D('',#{pt(p0)},#{dr(nrm)},#{dr(xr)})")
                pl = add(f"PLANE('',#{ax})")
                fids.append(add(f"ADVANCED_FACE('',(#{bound}),#{pl},.T.)"))
            sh = add(f"CLOSED_SHELL('',({','.join('#%d' % x for x in fids)}))")
            br = add(f"MANIFOLD_SOLID_BREP('{self.nome}',#{sh})")
            brep_ids.append(br)
            col = add(f"COLOUR_RGB('',{cor[0]},{cor[1]},{cor[2]})")
            fas = add(f"FILL_AREA_STYLE_COLOUR('',#{col})")
            fs = add(f"FILL_AREA_STYLE('',(#{fas}))")
            sfa = add(f"SURFACE_STYLE_FILL_AREA(#{fs})")
            ssd = add(f"SURFACE_SIDE_STYLE('',(#{sfa}))")
            ssu = add(f"SURFACE_STYLE_USAGE(.BOTH.,#{ssd})")
            psa = add(f"PRESENTATION_STYLE_ASSIGNMENT((#{ssu}))")
            styled.append(add(f"STYLED_ITEM('',(#{psa}),#{br})"))

        shape = add(f"ADVANCED_BREP_SHAPE_REPRESENTATION('',(#{axis0},{','.join('#%d' % x for x in brep_ids)}),#{ctx})")
        add(f"SHAPE_DEFINITION_REPRESENTATION(#{pds},#{shape})")
        add(f"MECHANICAL_DESIGN_GEOMETRIC_PRESENTATION_REPRESENTATION('',({','.join('#%d' % x for x in styled)}),#{ctx})")

        txt = ("ISO-10303-21;\nHEADER;\nFILE_DESCRIPTION(('modelo simples PMI'),'2;1');\n"
               f"FILE_NAME('{self.nome}.step','2026-12-03T00:00:00',(''),(''),'','','');\n"
               "FILE_SCHEMA(('AUTOMOTIVE_DESIGN { 1 0 10303 214 1 1 1 1 }'));\nENDSEC;\nDATA;\n"
               + "".join(f"#{i + 1}={s};\n" for i, s in enumerate(L)) + "ENDSEC;\nEND-ISO-10303-21;\n")
        with open(os.path.join(AQUI, self.nome + ".step"), "w", encoding="ascii") as f:
            f.write(txt)


# Jack 3,5 mm PJ-320D horizontal (entrada do plugue para -x)
m = Modelo("Jack_3.5mm_PJ320D_Horizontal")
m.box(-6.225, 5.575, -2.9, 2.9, 0.0, 5.0, PRETO)
m.cyl_x(-8.225, -6.225, 0, 2.6, 2.4, PRATA)
m.cyl_x(-8.3, -7.2, 0, 2.6, 1.6, PRETO)
m.box(-6.0, 5.3, -2.95, 2.95, 0.0, 0.5, PRATA)
m.salva()

# USB-C TYPE-C-31-M-12 (boca para +y)
m = Modelo("USB_C_Receptacle_HRO_TYPE-C-31-M-12")
m.box(-4.47, 4.47, -3.65, 3.65, 0.0, 3.26, PRATA)
m.box(-3.7, 3.7, 2.0, 3.67, 0.75, 2.5, PRETO)
m.box(-3.2, 3.2, -1.0, 3.0, 1.35, 1.9, CINZA)
m.salva()

# B0305S-1WR3 (SIP-4, 4 pinos a 2,54 mm em x=0, y=0..7,62)
m = Modelo("Converter_B0305S_SIP4")
m.box(-1.785, 4.535, -2.01, 9.71, 0.4, 10.2, (0.12, 0.13, 0.18))
for i in range(4):
    m.box(-0.25, 0.25, i * 2.54 - 0.25, i * 2.54 + 0.25, -3.0, 0.4, OURO)
m.salva()

# Botao tatil XKB TS-1187A (5,1 x 5,1 mm)
m = Modelo("SW_Push_1P1T_XKB_TS-1187A")
m.box(-2.4, 2.4, -2.4, 2.4, 0.0, 1.2, PRETO)
m.box(-2.5, 2.5, -2.5, 2.5, 1.0, 1.25, PRATA)
m.cyl_z(0, 0, 1.25, 1.75, 1.3, CINZA)
for sx in (-1, 1):
    for sy in (-1, 1):
        m.box(min(sx * 2.4, sx * 3.3), max(sx * 2.4, sx * 3.3), sy * 1.875 - 0.375, sy * 1.875 + 0.375, 0.0, 0.25, PRATA)
m.salva()
print("ok")
