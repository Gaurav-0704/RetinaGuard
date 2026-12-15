"""
Security regression tests.

These pin down the fixes for the access-control, CSRF, upload-validation
and model-loading issues found in review, so they cannot silently regress.
"""

import io
import json
import os
import pickle
import re
from unittest.mock import patch

import numpy as np
import pytest
import torch

from backend.models.scan import Scan
from tests.conftest import login, logout, png_bytes
from tests.test_scans import MOCK_RESULT


def make_scan(db, owner, filename, upload_dir=None, grade=2):
    scan = Scan(
        user_id=owner.id,
        filename=filename,
        predicted_class=grade,
        class_name="Moderate DR",
        confidence=70.0,
        demo_mode=True,
    )
    scan.probabilities = [0.1, 0.1, 0.6, 0.1, 0.1]
    db.session.add(scan)
    db.session.commit()
    if upload_dir:
        with open(os.path.join(upload_dir, filename), "wb") as fh:
            fh.write(png_bytes())
    return scan


@pytest.fixture()
def upload_dir(app):
    return app.config["UPLOAD_FOLDER"]


# ── Uploaded images are health data ─────────────────────────────
class TestUploadedImageAccess:
    def test_anonymous_cannot_fetch_image(self, client, patient_user, db, upload_dir):
        make_scan(db, patient_user, "anon.png", upload_dir)
        resp = client.get("/uploads/anon.png")
        assert resp.status_code == 302
        assert "login" in resp.headers["Location"]

    def test_owner_can_fetch_image(self, client, patient_user, db, upload_dir):
        make_scan(db, patient_user, "mine.png", upload_dir)
        login(client, patient_user.email, "testpass1")
        resp = client.get("/uploads/mine.png")
        assert resp.status_code == 200
        assert "no-store" in resp.headers["Cache-Control"]
        logout(client)

    def test_other_patient_cannot_fetch_image(self, client, patient_user,
                                              other_patient_user, db, upload_dir):
        make_scan(db, patient_user, "secret.png", upload_dir)
        login(client, other_patient_user.email, "testpass1")
        assert client.get("/uploads/secret.png").status_code == 404
        logout(client)

    def test_unknown_file_is_404_even_if_on_disk(self, client, patient_user, upload_dir):
        with open(os.path.join(upload_dir, "orphan.png"), "wb") as fh:
            fh.write(png_bytes())
        login(client, patient_user.email, "testpass1")
        assert client.get("/uploads/orphan.png").status_code == 404
        logout(client)

    def test_doctor_cannot_fetch_other_doctors_patient_image(
            self, client, patient_user, doctor_user, other_doctor_user, db, upload_dir):
        patient_user.assigned_doctor_id = other_doctor_user.id
        make_scan(db, patient_user, "theirs.png", upload_dir)
        login(client, doctor_user.email, "testpass1")
        assert client.get("/uploads/theirs.png").status_code == 404
        logout(client)


# ── Doctor ↔ patient authorization ──────────────────────────────
class TestDoctorAuthorization:
    def test_doctor_cannot_view_other_doctors_patient(
            self, client, patient_user, doctor_user, other_doctor_user, db):
        patient_user.assigned_doctor_id = other_doctor_user.id
        db.session.commit()
        login(client, doctor_user.email, "testpass1")
        assert client.get(f"/doctor/patients/{patient_user.id}").status_code == 404
        logout(client)

    def test_doctor_can_view_own_and_unassigned_patients(
            self, client, patient_user, other_patient_user, doctor_user, db):
        patient_user.assigned_doctor_id = doctor_user.id
        db.session.commit()
        login(client, doctor_user.email, "testpass1")
        assert client.get(f"/doctor/patients/{patient_user.id}").status_code == 200
        assert client.get(f"/doctor/patients/{other_patient_user.id}").status_code == 200
        logout(client)

    def test_doctor_cannot_view_another_doctor_as_patient(
            self, client, doctor_user, other_doctor_user):
        login(client, doctor_user.email, "testpass1")
        assert client.get(f"/doctor/patients/{other_doctor_user.id}").status_code == 404
        logout(client)

    def test_doctor_cannot_view_scan_of_other_doctors_patient(
            self, client, patient_user, doctor_user, other_doctor_user, db):
        patient_user.assigned_doctor_id = other_doctor_user.id
        scan = make_scan(db, patient_user, "x.png")
        login(client, doctor_user.email, "testpass1")
        assert client.get(f"/scans/{scan.id}").status_code == 404
        logout(client)

    def test_other_patient_cannot_view_scan(self, client, patient_user,
                                            other_patient_user, db):
        scan = make_scan(db, patient_user, "y.png")
        login(client, other_patient_user.email, "testpass1")
        assert client.get(f"/scans/{scan.id}").status_code == 404
        logout(client)

    def test_result_page_shows_scan_owner_not_viewer(
            self, client, patient_user, doctor_user, db):
        patient_user.assigned_doctor_id = doctor_user.id
        scan = make_scan(db, patient_user, "z.png")
        login(client, doctor_user.email, "testpass1")
        html = client.get(f"/scans/{scan.id}").get_data(as_text=True)
        assert "Test Patient" in html
        logout(client)

    def test_cannot_claim_patient_assigned_to_other_doctor(
            self, client, patient_user, doctor_user, other_doctor_user, db):
        patient_user.assigned_doctor_id = other_doctor_user.id
        db.session.commit()
        login(client, doctor_user.email, "testpass1")
        resp = client.post("/doctor/api/assign",
                           json={"patient_id": patient_user.id, "action": "assign"})
        assert resp.status_code == 404
        db.session.refresh(patient_user)
        assert patient_user.assigned_doctor_id == other_doctor_user.id
        logout(client)

    def test_cannot_unassign_other_doctors_patient(
            self, client, patient_user, doctor_user, other_doctor_user, db):
        patient_user.assigned_doctor_id = other_doctor_user.id
        db.session.commit()
        login(client, doctor_user.email, "testpass1")
        resp = client.post("/doctor/api/assign",
                           json={"patient_id": patient_user.id, "action": "unassign"})
        assert resp.status_code in (403, 404)
        db.session.refresh(patient_user)
        assert patient_user.assigned_doctor_id == other_doctor_user.id
        logout(client)

    def test_can_claim_unassigned_patient_then_unassign(
            self, client, patient_user, doctor_user, db):
        login(client, doctor_user.email, "testpass1")
        resp = client.post("/doctor/api/assign",
                           json={"patient_id": patient_user.id, "action": "assign"})
        assert resp.status_code == 200
        db.session.refresh(patient_user)
        assert patient_user.assigned_doctor_id == doctor_user.id
        resp = client.post("/doctor/api/assign",
                           json={"patient_id": patient_user.id, "action": "unassign"})
        assert resp.status_code == 200
        db.session.refresh(patient_user)
        assert patient_user.assigned_doctor_id is None
        logout(client)

    def test_assign_rejects_bad_payload(self, client, doctor_user):
        login(client, doctor_user.email, "testpass1")
        resp = client.post("/doctor/api/assign", json={"patient_id": "1", "action": "x"})
        assert resp.status_code == 400
        logout(client)

    def test_patient_cannot_use_assign_api(self, client, patient_user):
        login(client, patient_user.email, "testpass1")
        resp = client.post("/doctor/api/assign",
                           json={"patient_id": patient_user.id, "action": "assign"})
        assert resp.status_code == 403
        logout(client)


class TestNotesAuthorization:
    @pytest.mark.parametrize("url", ["/scans/{id}/notes", "/doctor/scans/{id}/notes"])
    def test_unassigned_doctor_cannot_write_notes(self, client, patient_user,
                                                  doctor_user, db, url):
        scan = make_scan(db, patient_user, "n1.png")
        login(client, doctor_user.email, "testpass1")
        resp = client.post(url.format(id=scan.id), json={"notes": "x"})
        assert resp.status_code == 403
        logout(client)

    @pytest.mark.parametrize("url", ["/scans/{id}/notes", "/doctor/scans/{id}/notes"])
    def test_other_doctor_cannot_write_notes(self, client, patient_user, doctor_user,
                                             other_doctor_user, db, url):
        patient_user.assigned_doctor_id = other_doctor_user.id
        scan = make_scan(db, patient_user, "n2.png")
        login(client, doctor_user.email, "testpass1")
        resp = client.post(url.format(id=scan.id), json={"notes": "x"})
        assert resp.status_code == 403
        db.session.refresh(scan)
        assert scan.doctor_notes is None
        logout(client)

    def test_patient_cannot_author_doctor_notes(self, client, patient_user, db):
        scan = make_scan(db, patient_user, "n3.png")
        login(client, patient_user.email, "testpass1")
        resp = client.post(f"/scans/{scan.id}/notes", json={"notes": "I am fine"})
        assert resp.status_code == 403
        logout(client)

    def test_assigned_doctor_can_write_notes_via_doctor_api(
            self, client, patient_user, doctor_user, db):
        patient_user.assigned_doctor_id = doctor_user.id
        scan = make_scan(db, patient_user, "n4.png")
        login(client, doctor_user.email, "testpass1")
        resp = client.post(f"/doctor/scans/{scan.id}/notes", json={"notes": "Refer."})
        assert resp.status_code == 200
        db.session.refresh(scan)
        assert scan.doctor_notes == "Refer."
        logout(client)


# ── Upload validation by content ────────────────────────────────
@pytest.fixture()
def mock_predict():
    with patch("backend.routes.scans.predict", return_value=MOCK_RESULT) as m:
        yield m


class TestUploadValidation:
    def _upload(self, client, data, name):
        return client.post("/scans/upload",
                           data={"image": (io.BytesIO(data), name)},
                           content_type="multipart/form-data")

    def test_non_image_with_image_extension_rejected(self, client, patient_user,
                                                     mock_predict):
        login(client, patient_user.email, "testpass1")
        resp = self._upload(client, b"<?php system($_GET['c']); ?>", "retina.png")
        assert resp.status_code == 400
        mock_predict.assert_not_called()
        logout(client)

    def test_truncated_image_rejected(self, client, patient_user, mock_predict):
        login(client, patient_user.email, "testpass1")
        resp = self._upload(client, png_bytes()[:60], "retina.png")
        assert resp.status_code == 400
        logout(client)

    def test_unsupported_real_format_rejected(self, client, patient_user, mock_predict):
        from PIL import Image
        buf = io.BytesIO()
        Image.new("RGB", (64, 64)).save(buf, format="GIF")
        login(client, patient_user.email, "testpass1")
        resp = self._upload(client, buf.getvalue(), "retina.png")
        assert resp.status_code == 400
        logout(client)

    def test_tiny_image_rejected(self, client, patient_user, mock_predict):
        login(client, patient_user.email, "testpass1")
        resp = self._upload(client, png_bytes((4, 4)), "retina.png")
        assert resp.status_code == 400
        logout(client)

    def test_saved_extension_follows_real_format(self, client, patient_user, db,
                                                 mock_predict):
        login(client, patient_user.email, "testpass1")
        resp = self._upload(client, png_bytes(), "retina.jpg")  # PNG bytes, .jpg name
        assert resp.status_code == 200
        scan = db.session.get(Scan, json.loads(resp.data)["scan_id"])
        assert scan.filename.endswith(".png")
        logout(client)

    def test_screening_failure_returns_error_not_result(self, client, patient_user,
                                                        upload_dir):
        from ml.predict import ScreeningError
        before = set(os.listdir(upload_dir))
        with patch("backend.routes.scans.predict", side_effect=ScreeningError("boom")):
            login(client, patient_user.email, "testpass1")
            resp = self._upload(client, png_bytes(), "retina.png")
            logout(client)
        assert resp.status_code == 500
        assert "error" in json.loads(resp.data)
        assert set(os.listdir(upload_dir)) == before  # file cleaned up


# ── CSRF ────────────────────────────────────────────────────────
@pytest.fixture()
def csrf_on(app):
    app.config["WTF_CSRF_ENABLED"] = True
    yield
    app.config["WTF_CSRF_ENABLED"] = False


class TestCSRF:
    def test_login_post_without_token_rejected(self, client, patient_user, csrf_on):
        resp = client.post("/login", data={"email": patient_user.email,
                                           "password": "testpass1"})
        assert resp.status_code == 400

    def test_login_with_token_from_page_succeeds(self, client, patient_user, csrf_on):
        html = client.get("/login").get_data(as_text=True)
        token = re.search(r'name="csrf_token" value="([^"]+)"', html).group(1)
        resp = client.post("/login", data={"email": patient_user.email,
                                           "password": "testpass1",
                                           "csrf_token": token})
        assert resp.status_code == 302
        client.get("/logout")

    def test_json_api_requires_header_token(self, client, patient_user, doctor_user,
                                            db, csrf_on):
        patient_user.assigned_doctor_id = doctor_user.id
        scan = make_scan(db, patient_user, "c.png")
        html = client.get("/login").get_data(as_text=True)
        token = re.search(r'name="csrf-token" content="([^"]+)"', html).group(1)
        client.post("/login", data={"email": doctor_user.email, "password": "testpass1",
                                    "csrf_token": token})
        no_token = client.post(f"/doctor/scans/{scan.id}/notes", json={"notes": "a"})
        assert no_token.status_code == 400
        with_token = client.post(f"/doctor/scans/{scan.id}/notes", json={"notes": "a"},
                                 headers={"X-CSRFToken": token})
        assert with_token.status_code == 200
        client.get("/logout")


# ── Model loading and inference hygiene ─────────────────────────
class _Evil:
    def __reduce__(self):
        return (os.system, ("echo pwned",))


class TestCheckpointLoading:
    def _state(self):
        from ml.model import build_model
        return build_model(pretrained=False).state_dict()

    def test_loads_checkpoint_with_numpy_metadata_weights_only(self, tmp_path):
        # Matches the published v1 checkpoint: val_qwk saved as np.float64.
        from ml.model import load_trained_model
        path = tmp_path / "ck.pth"
        torch.save({"model_state": self._state(), "epoch": 27,
                    "val_qwk": np.float64(0.88)}, path)
        model = load_trained_model(str(path), torch.device("cpu"))
        assert not model.training

    def test_refuses_pickled_code(self, tmp_path):
        from ml.model import load_trained_model
        path = tmp_path / "evil.pth"
        torch.save({"model_state": self._state(), "payload": _Evil()}, path)
        with pytest.raises(pickle.UnpicklingError):
            load_trained_model(str(path), torch.device("cpu"))

    def test_refuses_resolution_mismatch(self, tmp_path):
        from ml.config import IMAGE_SIZE
        from ml.model import load_trained_model
        path = tmp_path / "ck512.pth"
        torch.save({"model_state": self._state(), "image_size": IMAGE_SIZE + 132}, path)
        with pytest.raises(ValueError, match="trained at"):
            load_trained_model(str(path), torch.device("cpu"))

    def test_serving_resolution_matches_published_model(self):
        # The v1 release was trained and evaluated at 380 px (docs/RESULTS.md).
        from ml.config import IMAGE_SIZE
        assert IMAGE_SIZE == 380


class TestGradCAMHooks:
    def test_predict_does_not_leak_hooks(self, tmp_path):
        from PIL import Image
        import ml.predict as mp
        from ml.model import build_model

        model = build_model(pretrained=False).eval()
        img = tmp_path / "r.png"
        Image.new("RGB", (64, 64), (120, 40, 20)).save(img)
        layer = model.features[-1]
        before = (len(layer._forward_hooks), len(layer._backward_hooks))
        with patch("ml.predict._get_model", return_value=(model, torch.device("cpu"))):
            r1 = mp.predict(str(img))
            r2 = mp.predict(str(img))
        assert (len(layer._forward_hooks), len(layer._backward_hooks)) == before
        assert r1["demo_mode"] is False and r1["gradcam_image"].startswith("data:image/png")
        assert r1["predicted_class"] == r2["predicted_class"]
