import numpy as np
from scipy.spatial import cKDTree

from models.experimento import Experimento
from pipeline.etapa import EtapaPipeline


def diez_vecinos(posiciones):
    posiciones = np.asarray(posiciones, dtype=float)
    if len(posiciones) < 11:
        return np.full(len(posiciones), np.nan)
    distancias, indices = cKDTree(posiciones).query(posiciones, k=11)
    distancias[indices == np.arange(len(posiciones))[:, None]] = np.inf
    return np.sort(distancias, axis=1)[:, :10].mean(axis=1)


class EspaciamientoLocal(EtapaPipeline[list[Experimento], list[Experimento]]):
    def ejecutar(self, entrada, contexto):
        for e in entrada:
            d = e.datos
            s10 = np.full(len(d), np.nan)
            vecinos = np.zeros(len(d), dtype=int)
            for indices in d.groupby("frame", sort=False).indices.values():
                indices = indices[d.en_region.iloc[indices].to_numpy()]
                if len(indices):
                    s10[indices] = diez_vecinos(d.iloc[indices][["x", "y"]].to_numpy())
                    vecinos[indices] = min(10, len(indices) - 1)
            d["s10_m"] = s10
            d["n_vecinos"] = vecinos
            d["par_modelo_valido"] = d.en_region & d.s10_m.notna() & d.velocidad_frame_m_s.notna()
            e.resultados_colectivos["espaciamiento_medio_m"] = d.loc[d.par_modelo_valido, "s10_m"].mean()
            e.validacion["observaciones_sin_diez_vecinos"] = int((d.en_region & d.s10_m.isna()).sum())
            print(f"  {e.nombre}: espaciamiento K=10, {int(d.par_modelo_valido.sum())} pares válidos")
        return entrada
