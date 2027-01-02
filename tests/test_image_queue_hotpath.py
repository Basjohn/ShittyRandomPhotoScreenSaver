"""Image queue prefetch work must scale with the requested preview, not source count."""
from pathlib import Path
from engine.image_queue import ImageQueue
from sources.base_provider import ImageMetadata, ImageSourceType


def _meta(n):
    return ImageMetadata(ImageSourceType.FOLDER, 'test', str(n), local_path=Path(f'/art/{n}.png'))


def test_banned_preview_does_not_clone_rejected_source_catalogue():
    q = ImageQueue(shuffle=False)
    items = [_meta(i) for i in range(500)]
    q.add_images(items)
    q.set_image_ban_predicate(lambda meta: int(meta.image_id) != 42)
    class RejectedCatalogue(list):
        def __iter__(self):
            raise AssertionError('Preview traversed the rejected full catalogue')
    q._images = RejectedCatalogue(q._images)
    assert [item.image_id for item in q.preview_upcoming(3)] == ['42', '42', '42']
