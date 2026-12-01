"""사전학습 모델 자리에 넣는 모의 예측기.

실제 모델이 아니다. 정답 윤곽(truth_buildings.gpkg)을 읽고 오류를 섞어 확률 지도를 만든다.
따라서 이 결과로 잰 정확도는 모델 성능이 아니다.

실제 모델로 바꿀 때는 같은 predict(tile, transform) 메서드를 가진 클래스를 만들면 된다.
"""

import geopandas as gpd
import numpy as np
from rasterio.features import rasterize
from shapely.geometry import Point, Polygon, box
from shapely.ops import unary_union


def distort(geom, noise, rng):
    """건물 전체를 부풀리거나 줄이고, 윤곽의 점을 조금씩 흔든다."""
    grown = geom.buffer(rng.uniform(-noise, noise) * 0.8, join_style="mitre")
    ring = np.array(grown.segmentize(2.0).exterior.coords)[:-1]
    ring += np.clip(rng.normal(0, noise * 0.3, ring.shape), -noise * 0.6, noise * 0.6)
    return Polygon(ring).buffer(0)


class MockPredictor:
    name = "mock"

    def __init__(self, truth_path, settings, bounds):
        rng = np.random.default_rng(settings["seed"])
        truth = gpd.read_file(truth_path)
        missed = set(
            rng.choice(len(truth), size=settings["missed_buildings"], replace=False).tolist()
        )

        shapes = [
            (distort(geom, settings["boundary_noise_m"], rng), rng.uniform(0.7, 0.98))
            for i, geom in enumerate(truth.geometry)
            if i not in missed
        ]

        left, bottom, right, top = bounds
        occupied = unary_union(list(truth.geometry)).buffer(5)

        def random_point(margin):
            return rng.uniform(left + margin, right - margin), rng.uniform(bottom + margin, top - margin)

        added, attempts = 0, 0
        while added < settings["false_positives"]:
            attempts += 1
            if attempts > 10000:
                raise RuntimeError("가짜 검출을 놓을 빈자리를 찾지 못했습니다.")
            x, y = random_point(20)
            fake = box(x, y, x + rng.uniform(6, 14), y + rng.uniform(6, 14))
            if fake.intersects(occupied):
                continue
            shapes.append((fake, rng.uniform(0.4, 0.65)))
            occupied = occupied.union(fake.buffer(5))
            added += 1

        for _ in range(settings["noise_blobs"]):
            blob = Point(random_point(5)).buffer(rng.uniform(0.5, 2.0))
            if not blob.intersects(occupied):
                shapes.append((blob, rng.uniform(0.5, 0.9)))

        # 확률이 높은 모양이 나중에 칠해지도록 정렬한다.
        self.shapes = sorted(shapes, key=lambda item: item[1])

    def predict(self, tile, transform):
        """tile(밴드, 행, 열)에 대한 건물 확률 지도를 돌려준다. 모의 예측은 영상 값을 쓰지 않는다."""
        return rasterize(
            self.shapes,
            out_shape=tile.shape[1:],
            transform=transform,
            fill=0.0,
            dtype="float32",
        )
