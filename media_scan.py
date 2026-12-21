"""Decode local images only. No QR destination is contacted."""
import io, re, subprocess, os, ipaddress
from urllib.parse import urlsplit, parse_qs
from PIL import Image, ImageOps, ImageDraw, ImageFont, UnidentifiedImageError

def image_bytes(im):
    buf=io.BytesIO()
    im.save(buf,'PNG')
    return buf.getvalue()

def picture(raw):
    if not raw or len(raw)>5_000_000: raise ValueError('Use a PNG or JPEG up to 5 MB.')
    try:
        with Image.open(io.BytesIO(raw),formats=['PNG','JPEG']) as im:
            if im.width*im.height>10_000_000 or max(im.size)>8000 or getattr(im,'n_frames',1)!=1:
                raise ValueError('Use a single image up to 10 megapixels and 8,000 pixels per side.')
            return ImageOps.exif_transpose(im).convert('RGB')
    except (OSError,Image.DecompressionBombError,UnidentifiedImageError) as e:
        raise ValueError('Invalid PNG or JPEG.') from e

from runtime_guard import OCR,limited

@limited(OCR)
def ocr(im,lang):
    if lang not in ('eng','hin+eng','mar+eng','eng+hin+mar'):raise ValueError('Invalid language.')
    im=ImageOps.autocontrast(im.convert('L'))
    im.thumbnail((2400,3000))
    if im.width<900 and im.height<1500: im=im.resize((2*im.width,2*im.height))
    try:
        p=subprocess.run(['tesseract','stdin','stdout','-l',lang,'--psm','6'],input=image_bytes(im),
                         capture_output=True,timeout=14,env={**{k:os.environ[k] for k in ('PATH','TESSDATA_PREFIX','LANG','SYSTEMROOT') if k in os.environ},'OMP_THREAD_LIMIT':'1'})
    except (OSError,subprocess.TimeoutExpired) as e:
        raise ValueError('OCR unavailable or timed out. Try a smaller crop or paste the text.') from e
    if p.returncode or b'Failed loading language' in p.stderr:
        raise ValueError('OCR language unavailable. Try English or paste the text.')
    result=p.stdout.decode('utf8',errors='replace').strip()
    if not result:raise ValueError('No readable text. Try a closer crop.')
    if len(result)>10000:raise ValueError('Crop to one message under 10,000 characters.')
    return result

def analyse_code(text):
    if not text or len(text)>4096 or re.search(r'[\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069]',text):
        return 'Unrecognised payload',['Empty, oversized or hidden control characters'],[]
    try:
        u=urlsplit(text)
        host=(u.hostname or '').encode('idna').decode('ascii')
        _=u.port
    except (ValueError,UnicodeError):
        return 'Malformed payload',['Invalid address'],[]
    flags=[]; details=[]
    if u.scheme=='upi' and host=='pay':
        params=parse_qs(u.query,keep_blank_values=True)
        if any(len(v)!=1 for v in params.values()): flags.append('Duplicate payment fields')
        payee=params.get('pa',[''])[0]
        if not re.fullmatch(r'[\w.-]{2,128}@[a-zA-Z0-9.-]{2,64}',payee):flags.append('Missing or unusual payee ID')
        else:details.append('Masked payee  '+payee[0]+'***@'+payee.split('@')[-1])
        amount=params.get('am',[''])[0]
        if amount and len(params.get("am",[]))==1:
            if not re.fullmatch(r'[0-9]{1,10}(?:\.[0-9]{1,2})?',amount) or float(amount)<=0:flags.append('Invalid payment amount')
            else:details.append('Requested amount  '+amount)
        if params.get('cu',['INR'])[0]!='INR': flags.append('Unexpected currency')
        if params.get('url') or u.fragment or u.username or u.path not in ('','/'):flags.append('Extra destination or unusual routing')
        return 'UPI payment request',flags,details
    if u.scheme in ('http','https'):
        if not host:return 'Malformed web link',['Missing host'],[]
        if u.scheme=='http':flags.append('Unencrypted HTTP')
        if u.username is not None:flags.append('Embedded credentials or misleading user information')
        if 'xn--' in host:flags.append('Internationalised domain')
        if host in {'bit.ly','tinyurl.com','t.co','is.gd','shorturl.at'}:flags.append('Shortened URL')
        if len(host.split('.'))>4:flags.append('Many subdomains')
        if '\\' in text or '%' in host or ' ' in host:flags.append('Unusual host encoding')
        try:ipaddress.ip_address(host);flags.append('Numeric IP address')
        except ValueError:pass
        return 'Web link',flags,['Host  '+host.replace('.','[.]')]
    return 'Other QR content',['Unsupported content. Review manually.'],[]

def decode(im):
    import zxingcpp
    codes=zxingcpp.read_barcodes(im,formats=zxingcpp.BarcodeFormat.QRCode)
    if not codes:raise ValueError('No QR code found. Try a clear square crop.')
    if len(codes)>8:raise ValueError('Too many codes. Crop to one area.')
    return [analyse_code(c.text) for c in codes]

def sample(qr):
    if qr:
        import qrcode
        return image_bytes(qrcode.make('upi://pay?pa=demo@example&am=250&am=500&cu=INR').convert('RGB'))
    im=Image.new('RGB',(850,162),'white')
    font=ImageFont.truetype('DejaVuSans.ttf',32)
    ImageDraw.Draw(im).multiline_text((24,24),'Your bank account is blocked.\nVerify your OTP immediately.',font=font,fill='black',spacing=12)
    return image_bytes(im)

def page_ui(hero,demo,go):
    import streamlit as st
    from hashlib import sha256
    ss=st.session_state
    hero('Screenshot & QR scanner','Extract editable message text or inspect QR payment and web links without opening them.')
    st.caption('Server-side processing. Upload only redacted or fictional images. Remove private details before uploading.')
    qr=st.radio('Scan type',['Screenshot OCR','QR analysis'],horizontal=True)=='QR analysis'
    lang='eng'
    if not qr:
        langs={'English':'eng','Hindi + English':'hin+eng','Marathi + English':'mar+eng','Mixed scripts':'eng+hin+mar'}
        lang=langs[st.selectbox('OCR language',list(langs))]
    f=st.file_uploader('PNG or JPEG · 5 MB maximum',max_upload_size=5,type=['jpg','jpeg','png'],key=f"image_{qr}_{ss.get('upload_id',0)}")
    if f and f.size>5000000: st.error('Image too large.');return
    raw=f.getvalue() if f else sample(qr)
    token=sha256(raw+lang.encode()+str(qr).encode()).hexdigest()
    if ss.get('media_token')!=token:
        ss.pop('media_result',None)
        ss.pop('ocr_edit',None)
        ss.media_token=token
    try:
        im=picture(raw)
        st.image(im,width=min(520,im.width),caption='Uploaded image' if f else 'Fictional example')
        if st.button('Inspect QR code' if qr else 'Extract text',type='primary'):
            ss.pop('media_result',None)
            ss.media_result=decode(im) if qr else ocr(im,lang)
            if not qr:ss.ocr_edit=ss.media_result
    except (ValueError,RuntimeError,OSError) as e:
        st.warning(str(e) if isinstance(e,ValueError) else 'Image processing failed. Try another crop.')
        return
    if 'media_result' not in ss:return
    if qr:
        for kind,flags,details in ss.media_result:
            with st.container(border=True):
                st.subheader(kind)
                for detail in details:st.text(detail)
                if flags:st.warning(' · '.join(flags))
                else:st.info('No configured structural indicators matched. Safety is unknown.')
                st.caption('No payment initiated. This check cannot verify ownership or reputation.')
    else:
        txt=st.text_area('Review and redact extracted text',key='ocr_edit',max_chars=10000)
        def submit():
            demo(ss.ocr_edit)
            go('Message scanner')
        st.button('Analyse reviewed text',disabled=not txt.strip(),on_click=submit)
