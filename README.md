**261228 13:32 Modified**




# VIBE-FASHION 쇼핑몰 구축 프로젝트

Flask 앱 팩토리 패턴으로 만든 한국어 패션 쇼핑몰 데모입니다. 이 프로젝트는 바이브코딩 실습용으로 만들어졌습니다. 

## 실행 방법

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
# .env에 Supabase 설정을 입력하세요
python app.py
```

브라우저에서 `http://127.0.0.1:5000`을 여세요. `.env`의 `SUPABASE_URL`에는 대시보드 주소가 아닌 프로젝트 API URL(`https://<project-ref>.supabase.co`)을 입력하고, `SUPABASE_PUBLISHABLE_KEY`를 설정하세요. 마이페이지 비밀번호 변경 기능에는 `SUPABASE_SECRET_KEY`(또는 기존 `SUPABASE_SERVICE_ROLE_KEY`)도 필요합니다. 이 서버 전용 키는 절대 브라우저에 노출하거나 소스 저장소에 커밋하지 마세요. `SITE_URL`은 인증 링크에 사용할 앱의 기본 URL이며, 기본값은 `http://localhost:5000`입니다.

로컬에서 데모 주문 row를 만들려면 `.env`에 `FLASK_TESTING=1`을 설정하고 서버를 재시작하세요. 기본값은 비활성화입니다. 로그인한 사용자의 JWT로 `orders`와 `order_items`에 저장하며 주문 상태는 `pending`으로 유지됩니다. 이 경로는 결제를 완료하거나 재고를 차감·장바구니를 비우지 않습니다. 현재 Supabase RLS 및 권한 설정에서 JWT 사용자에게 허용된 동작만 수행하며, `SUPABASE_SECRET_KEY`나 RPC를 사용하지 않습니다.

이메일 인증과 소셜 로그인을 위해 Supabase 대시보드의 **Authentication → URL Configuration → Redirect URLs**에 `SITE_URL/auth/confirm`, `SITE_URL/auth/callback`, `SITE_URL/auth/reset-password`를 허용하세요. Microsoft 로그인을 사용하려면 **Authentication → Sign In / Providers → Azure**에서 Microsoft Entra 앱 정보를 설정하고, 로그인 링크는 `/auth/microsoft`를 사용하세요. **Authentication → Email Templates → Confirm signup**에서 확인 링크는 기본 `{{ .ConfirmationURL }}`을 사용하세요.

```html
<a href="{{ .ConfirmationURL }}">이메일 인증하기</a>
```

인증 후 Supabase PKCE 코드는 Flask 콜백에서 교환되며, verifier와 인증 토큰은 서버 측 세션에 저장됩니다. 브라우저 쿠키에는 세션 식별자만 들어갑니다. **Reset Password** 템플릿도 `{{ .ConfirmationURL }}`을 사용하면 됩니다. 공개 키에 활성 추천 상품 및 관련 카테고리를 읽을 수 있는 권한이 필요합니다. 조회에 실패하면 오류를 로그에 남기고 상품을 표시하지 않습니다. Bootstrap과 상품 이미지를 불러오려면 인터넷 연결이 필요합니다.

로그인 보호 라우트에서는 `routes.auth.get_user_supabase_client()`가 요청별 Supabase 클라이언트를 반환하고 사용자의 JWT를 PostgREST `Authorization: Bearer` 헤더로 전달합니다. `profiles`, `carts`, `orders`, `refunds` 등 사용자 소유 테이블은 이 클라이언트를 사용하고 Supabase RLS 정책으로 행 접근을 제한하세요. 서비스 키로 대체하지 않습니다.

### Azure App Service 설정

Azure Portal의 App Service **Settings → Environment variables → App settings**에 다음 값을 설정하세요. 설정을 저장하면 앱이 재시작됩니다.

- `SUPABASE_URL`: Supabase 프로젝트 API URL
- `SUPABASE_PUBLISHABLE_KEY`: Supabase 공개 키
- `SUPABASE_SECRET_KEY` 또는 `SUPABASE_SERVICE_ROLE_KEY`: 관리자 비밀번호 변경 API용 서버 전용 키. 공개 저장소·브라우저에 노출하지 마세요.
- `SITE_URL`: 배포된 사이트의 HTTPS 기본 주소(예: `https://<app-name>.azurewebsites.net`)
- `SECRET_KEY`: 길고 임의인 고정 문자열. 배포 재시작 후에도 Flask 로그인 세션을 유지하려면 반드시 고정값을 설정하세요. 기존 `FLASK_SECRET_KEY` 이름도 지원합니다.
- `SESSION_FILE_DIR`: 서버 측 파일 세션 저장소 경로. Azure에서는 재시작 후에도 유지되는 영구 경로를 지정하고, 소스 저장소 외부에 두세요. 파일 권한은 앱 실행 계정만 읽고 쓸 수 있도록 제한하세요.

Supabase의 **Authentication → URL Configuration → Redirect URLs**에 `SITE_URL/auth/confirm`, `SITE_URL/auth/callback` 및 `SITE_URL/auth/reset-password`도 추가해야 합니다. HTTPS `SITE_URL`에서는 세션 쿠키에 `Secure`가 자동 적용됩니다. 파일 세션은 인스턴스 간 공유되지 않으므로 여러 Azure 인스턴스로 확장하기 전에는 공유 세션 저장소로 전환해야 합니다.

## 프로젝트 구조

```text
app.py              # 앱 팩토리와 개발 서버 실행
routes/             # 페이지, 장바구니, 인증 라우트
templates/          # Jinja 화면 템플릿
static/             # CSS와 JavaScript
```
