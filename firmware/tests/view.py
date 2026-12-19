"""Compare the target RGB565 screen against a separate desktop JPEG decoder."""
from media import OUT, compile_host, chart, cv2, np
import subprocess

if not __debug__:
    raise SystemExit("Enable Python assertions")
exe = compile_host("view", ["tests/view_test.c", "src/recorder.c", "src/view.c",
                            "third_party/tjpgd/tjpgd.c"], ["-Ithird_party/tjpgd", "-DTRAIL_VIEW_TEST"])
(OUT/"QVGA.JPG").write_bytes(chart(18))
img = cv2.imdecode(np.frombuffer(chart(26), np.uint8), 1)
(OUT/"VGA.JPG").write_bytes(cv2.imencode(".jpg", cv2.resize(img, (640, 480)))[1].tobytes())
subprocess.run([str(exe)], cwd=OUT, check=True)
for mode in ("QVGA", "VGA"):
    data = np.frombuffer((OUT/(mode+".bin")).read_bytes(), dtype="<u2").reshape(80, 160)
    bgr = np.stack(((data&31)*8, ((data>>5)&63)*4, (data>>11)*8), -1).astype(np.uint8)
    src = cv2.imdecode(np.frombuffer((OUT/(mode+".JPG")).read_bytes(), np.uint8), 1)
    ref = cv2.resize(src, (160, 120), interpolation=cv2.INTER_AREA)
    y = (np.arange(78)*119+38)//77
    x = (np.arange(104)*159+51)//103
    diff = cv2.absdiff(bgr[1:79, 1:105], ref[y[:, None], x])
    assert diff.mean() < 9 and diff.mean((1,2)).max() < 15
    assert np.unique(data[:, 106:]).size >= 3
    print(f"PASS {mode} LCD 160x80, image 104x78, max row MAE={diff.mean((1,2)).max():.2f}, "
          f"mean error={diff.mean():.2f}/255")
    (OUT/(mode+"-screen.png")).write_bytes(cv2.imencode(
        ".png", cv2.resize(bgr, (960, 480), interpolation=cv2.INTER_NEAREST))[1].tobytes())
