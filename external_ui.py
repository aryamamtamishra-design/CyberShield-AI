def external_page(hero,root):
    import json,pandas as pd,streamlit as st
    hero('India validation','Two external 2026 datasets evaluated against the frozen binary scam screening model.')
    records=json.loads((root/'external.json').read_text())
    st.info('Experimental screening only. The English three-class model, OCR, QR checks and automatic language routing are outside this evaluation.')
    for title,slug,detail in [
        ('Karan Verma','karanverma19/Indian_Multilingual_Scam_Message_Dataset','April 2026 · 49 of 120 examples retained after filtering. Small, realistic examples.'),
        ('Ridham115','Ridham115/indian-scam-sms-synthetic-audited','September 2026 · 1,195 in-scope examples. Synthetic messages with limited human review. mr_en means Romanised Marathi mixed with English.')]:
        st.subheader(title)
        st.caption(detail)
        d=pd.DataFrame([x for x in records if x['Slice'].startswith(title)])
        d['Slice']=d.Slice.str.split(' / ').str[-1]
        for k in ['Accuracy','Precision','Recall','F1']:d[k]=d[k].map('{:.1%}'.format)
        st.dataframe(d,hide_index=True,use_container_width=True)
        st.markdown(f'[Dataset and limitations](https://huggingface.co/datasets/{slug})')
    st.warning('322 false alarms and 55 missed scams on the larger set. No independent Devanagari Marathi test. Do not rely on a score alone.')
    st.write('Training used 9,740 records including 144 authored Marathi templates. We removed repeated text within each test set and excluded messages with character cosine similarity of 90% or more to training data. Related templates may remain. Scam is positive at a score of 0.50. FP means false alarm, FN means missed scam.')
    st.download_button('Export validation metrics',pd.DataFrame(records).to_csv(index=False),'india-validation.csv','text/csv')
    st.markdown('[Training source · ScamShield](https://huggingface.co/datasets/hindavipatil/scamshield-dataset)')
