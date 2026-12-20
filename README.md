# bdd-framework (bddkit): một framework BDD dùng chung cho nhiều website và app mobile

Một bộ code chung cho **mọi website** (Playwright, desktop và mobile web) và **app native**
(Appium, Android và iOS). Mỗi website hoặc app chỉ là một thư mục trong `projects/`.
Kế thừa các thực hành của [ATEST03-unit5-mock](https://github.com/TrangTT4T/ATEST03-unit5-mock):
BDD có truy vết requirement và risk, page object với `@page_action`, không dùng sleep cố định,
phát hiện flaky, evidence có che secret, Docker và CI/CD có quality gate.

```
bddkit/                 framework: GIỐNG NHAU cho mọi project, không sửa khi thêm website mới
  steps/generic.py      ~30 câu Gherkin dùng chung: click, fill, select, should see, ...
  drivers/web.py        Playwright: tìm phần tử theo tên như người dùng (text, label, placeholder)
  drivers/mobile.py     Appium: cùng các câu đó trên Android / iOS
  plugins/              nối với pytest: chọn project, tag rules, evidence, báo cáo, flaky
projects/<tên>/         MỌI THỨ về một website / app
  project.yaml          URL, môi trường, data, secret (env:), allow-list mạng, capability Appium
  locators.yaml         (tuỳ chọn) chỉ những phần tử framework không tự đoán được
  requirements.toml     danh sách requirement + risk
  features/*.feature    kịch bản Gherkin
  pages/, steps/        (tuỳ chọn) page object và step riêng khi cần logic (tính tiền, ...)
tests/                  test_scenarios.py nối feature của project vào pytest; unit/ = test của framework
docker/                 image chạy test (Playwright, pin theo digest), compose
docs/                   STEPS.md (danh sách step), ARCHITECTURE.md (thiết kế, quyết định)
```

## Các project mẫu

| Project | Loại | Minh hoạ |
|---|---|---|
| `local-demo` | web, **offline** | site tĩnh được framework tự serve: CI kiểm tra chính framework mà không cần internet; có known defect, test manual, `@phone` |
| `blazedemo` | web thật | step chung cho luồng mua vé + page object/step riêng cho phép tính giá; bắt được 2 lỗi thật của site (`known_defects`) |
| `shopify-demo` | web thật | **không có dòng code nào**: chỉ `project.yaml` + `.feature` |
| `settings-app` | **native mobile** | app Settings hệ thống trên Android/iOS qua Appium, cùng các step như web |

## Cài đặt

Cần Python 3.12+.

```bash
python -m venv .venv && . .venv/bin/activate
```

```bash
pip install -r requirements-dev.txt
```

```bash
python -m playwright install --with-deps chromium firefox webkit
```

```bash
cp .env.example .env
```

## Chạy

```bash
pytest --project local-demo -n 4                         # site offline, Chromium
```

```bash
pytest --project blazedemo -n 4 --browser firefox        # web thật, Firefox
```

```bash
pytest --project blazedemo -n 4 --device "iPhone 15" --browser webkit   # mobile web (giả lập iPhone)
```

```bash
pytest --project blazedemo -m smoke --env prod           # chỉ smoke, môi trường "prod" trong project.yaml
```

```bash
pytest --project settings-app --platform android         # app native (cần Appium server + emulator)
```

```bash
pytest tests/unit -n auto                                # test của framework, không cần browser
```

Mọi tuỳ chọn cũng đặt được qua biến môi trường (`BDD_PROJECT`, `BDD_PLATFORM`, `BDD_ENV`,
`BDD_UI_TIMEOUT_MS`, `APPIUM_SERVER`), ví dụ trong `.env`.

Kết quả nằm ở `reports/`: `report.html` (bảng có màu, mở bằng trình duyệt), `traceability.md`
(cùng nội dung, có biểu tượng màu 🟢 🔴 🟡 🟠 cho Job Summary của GitHub), `run.json`,
`junit.xml`, log JSON, `evidence/` (screenshot, HTML, lỗi của step hỏng), trace Playwright,
`manifest.json` (SHA-256; kiểm tra bằng `python -m bddkit.evidence reports`).

## Thêm một website mới (5 phút)

```bash
python -m bddkit new my-shop --url https://shop.example.com
```

```bash
pytest --project my-shop
```

Lệnh `new` tạo `projects/my-shop/` với một kịch bản smoke chạy được ngay. Sau đó viết kịch bản bằng
các step có sẵn ([docs/STEPS.md](docs/STEPS.md)):

```gherkin
@web
Feature: Đăng nhập

  @smoke @risk-high @REQ-MYSHOP-01
  Scenario: Người dùng đăng nhập thành công
    Given I open the "login" page
    When I fill "Email" with "{valid email}"
    And I fill "Password" with "{valid password}"
    And I click "Sign in"
    Then I should see "Welcome"
```

`"Email"`, `"Sign in"` được tìm **như người dùng nhìn thấy**: tên nút/link, label, placeholder,
text. Chỉ khi đoán sai hoặc có nhiều phần tử trùng tên thì mới thêm vào `locators.yaml`:

```yaml
Departure city: "select[name=fromPort]"     # chuỗi = selector web
Login:                                      # hoặc theo từng nền tảng
  web: "[data-test=login-button]"
  android: "accessibility id=test-LOGIN"
  ios: "accessibility id=test-LOGIN"
```

Với app native: `python -m bddkit new my-app --platform android`, rồi điền capability trong `project.yaml`.

## Data và secret

`{placeholder}` trong step lấy giá trị từ `data:` của `project.yaml`. Secret **không bao giờ** nằm
trong repo: viết `valid password: env:SHOP_PASSWORD` và đặt giá trị trong `.env` (git bỏ qua) hoặc,
trên CI, trong secret `BDD_ENV_FILE` (toàn bộ nội dung file `.env`). Mọi secret đang dùng được che
`***` trong log, evidence và báo cáo. Thiếu secret thì kịch bản bị *skip* và nói rõ biến cần đặt.
Có sẵn giá trị sinh ngẫu nhiên: `{random email}`, `{random name}`, `{random number}`, `{timestamp}`,
`{today}`; và giá trị ghi nhớ: `When I remember the text of "Total" as "total"` rồi dùng `{total}`.

## Quy tắc tag (giống ATEST03-unit5-mock)

Với `tag_rules: strict`, mỗi kịch bản phải có:
- ít nhất một `@REQ-...` có trong `requirements.toml`;
- đúng một `@risk-high|medium|low`, bằng risk cao nhất của các requirement đó;
- đúng một trong `@smoke` / `@regression`.

Sai quy tắc thì dừng ngay lúc collect, kèm danh sách lỗi.
`pytest --collect-only --fail-on-uncovered` báo các requirement chưa có kịch bản.

| Tag | Ý nghĩa |
|---|---|
| `@web`, `@android`, `@ios`, `@mobile-app` | chạy trên nền tảng nào (không có tag = mọi nền tảng) |
| `@phone` | web: chạy trong khung màn hình điện thoại có cảm ứng |
| `@defect-BUG-1` | lỗi đã biết (khai báo ở `known_defects`): *strict xfail*; lỗi được sửa thì test đỏ để nhắc cập nhật |
| `@manual` | chưa tự động hoá: skip, hiện là MANUAL trong traceability |
| `@not-webkit`, `@not-firefox`, `@not-chromium` | giới hạn đã biết của công cụ trên trình duyệt đó: skip kèm lý do, hiện là SKIPPED (không bao giờ tính là PASS); ghi lý do bằng comment trên kịch bản |

## Khi cần logic riêng: page object

Step chung phủ phần lớn kịch bản. Phép tính, widget phức tạp thì viết `projects/<tên>/pages/*.py`
(kế thừa `bddkit.pages.WebPage` hoặc `MobileScreen`, action có `@page_action`) và
`projects/<tên>/steps/*.py`: framework tự nạp. Xem `projects/blazedemo/`.

## Độ ổn định

- Không có `sleep`: Playwright tự chờ; tìm phần tử theo tên được poll tới timeout; mobile dùng `eventually()`.
- `network.allow` chặn host bên thứ ba (quảng cáo, tracker): nhanh hơn, ổn định hơn, không làm phiền hệ thống khác.
- Test fail được chạy lại 1 lần trong context mới. Pass ở lần chạy lại thì là **FLAKY**, không bao giờ tính là PASS (`--fail-on-flaky` để làm đỏ job).
- Mỗi kịch bản có browser context / phiên app riêng, nên `-n auto` an toàn.

## Docker

```bash
docker compose -f docker/compose.yaml build
```

```bash
BDD_PROJECT=blazedemo docker compose -f docker/compose.yaml run --rm tests -n 4 --browser webkit
```

## CI/CD (GitHub Actions): `.github/workflows/ci.yml`

1. **quality**: ruff, actionlint, unit test, tag rules và độ phủ requirement của *mọi* project,
   rồi chạy `local-demo` end to end (desktop và Pixel 7) để kiểm tra chính framework.
2. **plan**: ma trận project × trình duyệt/thiết bị, lấy từ `ci: targets` của từng project.
   Pull request chỉ chạy `@smoke` trên target đầu tiên.
3. **e2e**: mỗi ô của ma trận chạy trong image Docker, upload `reports-<project>-<target>`.
4. **android**: `settings-app` trên emulator Android qua Appium (chạy hằng đêm, hoặc chọn `android` khi Run workflow).
5. **quality-matrix**: gộp traceability mọi lần chạy vào một bảng. Fail nếu có lỗi không mong đợi
   hoặc có lần chạy không thực thi kịch bản nào (skip hết không phải là pass).
   Sau đó mở **một issue cho mỗi scenario fail** (xem bên dưới).

### Report và issue tự động khi fail

Mỗi report (`traceability.md`, `report.html`, Job Summary, `quality-matrix`) có:
- tỉ lệ pass và thời gian chạy;
- bảng **Problems**: scenario fail/flaky, **bước Gherkin bị lỗi**, dòng lỗi chính, thư mục evidence
  (ảnh chụp, HTML/XML đã che secret, JSON).

`python -m bddkit.issues all-reports/*/traceability.json` (bước cuối của job `quality-matrix`):

| Tình huống | Việc làm |
|---|---|
| Scenario fail, chưa có issue | mở issue mới, label `bdd-failure` + `project:<tên>` |
| Đã có issue đang mở | **không tạo thêm**: cập nhật số lần fail, target, run gần nhất; chỉ comment khi lỗi *mới* (lỗi khác, target khác) |
| Issue đã đóng (completed) | mở lại + comment "failing again" |
| Issue đóng kiểu *not planned* | giữ nguyên, không mở lại |
| Scenario pass lại trên **mọi** target từng fail | comment rồi đóng issue |
| Known defect (`@defect-BLAZE-1`, fail như dự kiến) | **một issue cho mỗi defect**, label `known-defect`, liệt kê mọi scenario và target bị ảnh hưởng; CI vẫn xanh |
| Known defect đã được sửa (scenario pass bất ngờ, CI đỏ) | comment "looks fixed" vào **chính issue đó** (không mở issue mới), nhắc gỡ tag và mục `known_defects` |
| Đã gỡ tag, scenario pass trên mọi target | đóng issue của defect |

Chống trùng: mỗi issue có một mã ẩn `<!-- bddkit:fingerprint=… -->` tính từ `project + Feature + Scenario`
(các dòng của một Scenario Outline dùng chung một issue); với known defect là `project + mã defect`.
Tắt issue cho known defect: `--no-known-defects`. Issue được tìm lại theo label, không qua
search (search có độ trễ), nên chạy lại job hay re-run cũng không tạo trùng. Chữ bạn tự viết thêm
ngoài khối của bddkit trong issue được giữ nguyên.

Không mở issue cho: flaky (thêm `--flaky` nếu muốn),
pull request (chỉ in ra những gì *sẽ* làm). Tối đa 10 issue mới mỗi lần chạy (`--max-new`), để
một website sập không mở 40 issue. Tắt khi Run workflow: bỏ chọn `issues`.
Xem trước, không ghi gì: thêm `--dry-run`.

Lưu ý: nếu ai đó gỡ label `bdd-failure` khỏi issue thì bddkit không thấy nó nữa và sẽ mở issue mới.

Run workflow thủ công: chọn `project`, `targets` (default, all, chromium, firefox, webkit, Pixel 7,
iPhone 15), `suite`, `env`, `android`, `fail_on_flaky`, `issues`. Secret: tạo **Settings → Secrets → Actions →
`BDD_ENV_FILE`** với nội dung file `.env`.
JUnit XML có sẵn cho Jenkins, GitLab, Azure DevOps.
