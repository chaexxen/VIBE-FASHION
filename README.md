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

브라우저에서 `http://127.0.0.1:5000`을 여세요. `.env`의 `SUPABASE_URL`에는 대시보드 주소가 아닌 프로젝트 API URL(`https://<project-ref>.supabase.co`)을 입력하고, `SUPABASE_PUBLISHABLE_KEY`를 설정하세요. 공개 키에 활성 추천 상품 및 관련 카테고리를 읽을 수 있는 권한이 필요합니다. 조회에 실패하면 오류를 로그에 남기고 상품을 표시하지 않습니다. Bootstrap과 상품 이미지를 불러오려면 인터넷 연결이 필요합니다.

## 프로젝트 구조

```text
app.py              # 앱 팩토리와 개발 서버 실행
routes/             # 페이지와 장바구니 라우트
templates/          # Jinja 화면 템플릿
static/             # CSS와 JavaScript
```
