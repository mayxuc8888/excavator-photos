# 중고 굴삭기 다국어 블로그 — 소스와 빌드

`blog/` 아래 정적 사이트는 이 폴더의 데이터와 템플릿으로 생성합니다.
`blog/` 안의 HTML은 손으로 고치지 말고 여기서 고친 뒤 다시 빌드하세요(다음 빌드에서 덮어씁니다).

## 구조

```
blog_src/
  build.py                       # 정적 페이지·robots.txt·sitemap.xml 생성
  data/site.json                 # 브랜드, 연락처, 12개 언어, 화면 문구(ui)
  data/posts/<slug>/meta.json    # 슬러그, 사진 목록, 사진 캡션(언어별)
  data/posts/<slug>/ko|en|uz|tg|ky|mn|kk|ru|vi|ar.json
                                 # 언어별 제목·설명·가격·제원표·본문 블록 (모든 글 필수)
  data/posts/<slug>/es|ur.json   # 스페인어·우르두어(선택 · 번역된 글에만 있으면 됨)
  templates/base.html            # <head> SEO(hreflang·OG·JSON-LD), 상단 바, 언어 바, 푸터
  templates/post.html            # 매물 상세
  templates/list.html            # 언어별 매물 목록
  templates/chooser.html         # /blog/ 언어 선택 + 최신 매물
blog/
  index.html                     # 언어 선택 (x-default)
  ko|en|uz|tg|ky|mn|kk|ru|vi|ar|es|ur/index.html   # 언어별 목록
  ko|en|uz|tg|ky|mn|kk|ru|vi|ar|es|ur/<slug>.html  # 글 1편 = 1파일 (es·ur은 번역된 글만)
  assets/style.css               # 공용 스타일
  assets/hx400l/01~18.jpg        # 매물 사진(1400px, 캡션 순서와 동일)
  assets/hx520a/01~19.jpg
robots.txt, sitemap.xml          # 저장소 루트 (모든 언어 페이지 + 메인 사이트)
```

## 빌드

```bash
python3 blog_src/build.py            # 생성
python3 blog_src/build.py --check    # 생성 후 검증(가격·캐논컬·hreflang·사진·사이트맵)
python3 blog_src/build.py --photos-from /path/to/work/blog_2026-12-13   # 업로드용 사진 복사까지
```

## 새 매물 올리기 (매일 반복할 작업)

1. 사진을 `blog/assets/<assetKey>/01.jpg …` 로 복사한다(권장 1400px, 4:3, 82% 품질).
2. `blog_src/data/posts/<model>-<serial>-<year>/` 폴더를 만들고 `meta.json` 작성
   (`slug`, `assetKey`, `date`, `sort`, `hero`, `photoNote`, `photos[{file, cap{ko,en,uz,tg,ky,mn,kk,ru,vi,ar}}]`).
3. 같은 폴더에 `ko.json` `en.json` `uz.json` `tg.json` `ky.json` `mn.json` `kk.json` `ru.json` `vi.json` `ar.json` 작성
   (`h1`, `seoTitle`, `description`, `summary`, `badge`, `quick`, `price{was,now,save,num}`, `specRows`, `blocks`, `ctaNote`, `tags`).
   스페인어(`es`)·우르두어(`ur`)는 번역이 있는 글에만 `es.json`/`ur.json`과 `meta.json`의 `cap.es/cap.ur`·`photoNote.es/ur`를 넣는다.
   번역이 없는 글은 해당 언어 목록에 올리지 않고, 언어 바 링크는 그 언어 목록(`/blog/<lang>/`)으로 안내해 404를 만들지 않는다.
4. `python3 blog_src/build.py --check` → 통과하면 `blog/`, `robots.txt`, `sitemap.xml`을 함께 커밋·푸시.

`blocks`에 쓸 수 있는 타입: `p`(문단, `<b>` 허용), `h2`(소제목), `ul`(목록, `items`), `spec`(제원표 — `specRows`를 표로 출력).

## 언어 규칙

- 한국어: `현대 음성중고유통센터` · `박현민 세일즈 디렉터`
- 한국어를 뺀 11개 언어: `KEEC` · `Korea Excavator Export Center` · `HYUNDAI ROBEX PARK, Sales Director`
- 오른쪽부터 쓰는 언어는 `ar`(아랍어)와 `ur`(우르두어, 나스탈리크 글꼴·줄간격 확대) — 둘 다 `dir="rtl"`, 나머지는 `dir="ltr"`
- 우르두어(`ur`)는 파키스탄(크라치 항), 스페인어(`es`)는 페루·남미(칼라오 항) 수출 문구를 사용한다.

## 가격 표기 규칙

- `price.num`은 숫자만(예: `265000000`) — JSON-LD와 `KRW 265,000,000` 표기에 쓰입니다.
- `price.was/now/save`는 언어별 완성 문장(예: `2억 8,000만 원 → 특가 2억 6,500만 원`).
- 한국어는 `2억 6,500만 원`처럼 만/억 단위, 외국어는 `265,000,000 KRW` 또는 현지 표기(예: `265,000,000 вон`, `265.000.000 KRW`)로 씁니다.

## SEO 체크리스트 (build.py가 자동 처리)

- `<title>`, `<meta name="description">`, `<link rel="canonical">`
- 12개 언어 목록 페이지·글별 실제 번역 언어의 `hreflang` + `x-default`(한국어) — `ar`·`ur` 페이지는 `dir="rtl"`
- Open Graph / Twitter 카드, `og:locale` 및 대체 로케일
- JSON-LD: 글은 `Product` + `Offer`(KRW), 목록은 `CollectionPage`
- `sitemap.xml`의 `xhtml:link` 대체 언어(글별 실제 번역 언어만), `robots.txt`의 Sitemap 경로
- `--check`는 hreflang 중복·빈링크, 내부 링크 404(상대 경로 전수 검사)까지 확인한다.
