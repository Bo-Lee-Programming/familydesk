"""Every fixed sentence of a letter, written ahead of time in the four other languages.

The letters are assembled from templates (replies.py), so what they mean does not have to be guessed by an AI: a small model
once read "Yes, my child may go" back to the parent as "might go". Dates, times, amounts and grades are placeholders here
([[DATE1]], [[TIME1]]...), filled by the same code as everywhere else. Only the parent's own sentence and the questions the
AI suggested for the teacher are still translated by the AI.
"""
import re

LANGS = ("es", "zh", "vi", "pt")
K = r"\[\[[A-Z]+\d+\]\]"  # any placeholder
OWN = {"Spanish": ("es", "español"), "Chinese": ("zh", "中文"), "Vietnamese": ("vi", "tiếng Việt"), "Portuguese": ("pt", "português")}
GR = {"es": " (grado {g})", "zh": "（{g}年级）", "vi": " (lớp {g})", "pt": " ({g}º ano)"}

# (English pattern, {language: sentence}); {n} child, {g} grade, {d} date, {t} time, {a} amount, {w} who, {l} language
P = [
    (r"The conference times offered for (?P<n>.+?) \(Grade (?P<g>\S+)\) on (?P<d>K) do not work for our family: (?P<t>.+)\.", {
        "es": "Las horas que ofrecen para la reunión de {n}{gr} el {d} no le sirven a nuestra familia: {t}.",
        "zh": "学校为 {n}{gr} 提供的 {d} 家长会时间我们家都不方便：{t}。",
        "vi": "Các giờ họp dành cho {n}{gr} vào {d} không phù hợp với gia đình chúng tôi: {t}.",
        "pt": "Os horários oferecidos para a reunião de {n}{gr} em {d} não servem para a nossa família: {t}."}),
    (r"My other child has a school event at that time\.", {
        "es": "Mi otro hijo o hija tiene un evento escolar a esa hora.", "zh": "我的另一个孩子那时有学校活动。",
        "vi": "Con khác của tôi có hoạt động ở trường vào giờ đó.", "pt": "Meu outro filho ou filha tem um evento escolar nesse horário."}),
    (r"Could you please offer us another time\?", {
        "es": "¿Podrían ofrecernos otra hora, por favor?", "zh": "请问可以给我们安排别的时间吗？",
        "vi": "Xin nhà trường cho chúng tôi một giờ khác được không?", "pt": "Poderiam nos oferecer outro horário, por favor?"}),
    (r"Could we please have the conference by phone\?", {
        "es": "¿Podríamos tener la reunión por teléfono, por favor?", "zh": "请问家长会可以改成电话进行吗？",
        "vi": "Chúng tôi có thể họp qua điện thoại được không?", "pt": "Poderíamos fazer a reunião por telefone, por favor?"}),
    (r"Could you please offer us another time, or a phone call\?", {
        "es": "¿Podrían ofrecernos otra hora o una llamada por teléfono, por favor?", "zh": "请问可以安排别的时间，或者改成打电话吗？",
        "vi": "Xin nhà trường cho chúng tôi một giờ khác, hoặc gọi điện thoại được không?",
        "pt": "Poderiam nos oferecer outro horário ou uma ligação por telefone, por favor?"}),
    (r"I would like the parent-teacher conference for (?P<n>.+?) \(Grade (?P<g>\S+)\) on (?P<d>K) at (?P<t>K)\.", {
        "es": "Quiero la reunión con el maestro de {n}{gr} el {d}, a las {t}.", "zh": "我想在 {d} {t} 参加 {n}{gr} 的家长会。",
        "vi": "Tôi muốn họp với giáo viên của {n}{gr} vào {d}, lúc {t}.", "pt": "Quero a reunião com o professor de {n}{gr} em {d}, às {t}."}),
    (r"I would like a (?P<l>\w+) interpreter at the conference, please\.", {
        "es": "Quiero un intérprete de {l} en la reunión, por favor.", "zh": "请在家长会上为我安排一位{l}翻译。",
        "vi": "Xin cho tôi một thông dịch viên {l} trong buổi họp.", "pt": "Quero um intérprete de {l} na reunião, por favor."}),
    (r"I am returning the form for (?P<n>.+?) \(Grade (?P<g>\S+)\)\.", {
        "es": "Les devuelvo el formulario de {n}{gr}.", "zh": "我现在交回 {n}{gr} 的表格。",
        "vi": "Tôi gửi lại đơn của {n}{gr}.", "pt": "Estou devolvendo o formulário de {n}{gr}."}),
    (r"My answer: .*\b(?:not|cannot|can't|won't)\b.*\b(?:go|attend|participate|take part|join|permission)\b.*", {
        "es": "Mi respuesta: NO. No doy permiso para que mi hijo o hija vaya.", "zh": "我的回答：不同意。我不允许我的孩子参加。",
        "vi": "Câu trả lời của tôi: KHÔNG. Tôi không cho phép con tôi đi.", "pt": "Minha resposta: NÃO. Não dou permissão para meu filho ou filha ir."}),
    (r"My answer: (?!.*\b(?:not|cannot|can't|won't)\b).*\b(?:may|can|will|give|gives|has|have)\b.*\b(?:go|attend|participate|take part|join|permission)\b.*", {
        "es": "Mi respuesta: SÍ. Doy permiso para que mi hijo o hija vaya.", "zh": "我的回答：同意。我允许我的孩子参加。",
        "vi": "Câu trả lời của tôi: CÓ. Tôi cho phép con tôi đi.", "pt": "Minha resposta: SIM. Dou permissão para meu filho ou filha ir."}),
    (r"I am sending (?P<a>K) in cash\.", {
        "es": "Envío {a} en efectivo.", "zh": "我附上现金 {a}。", "vi": "Tôi gửi {a} tiền mặt.", "pt": "Estou enviando {a} em dinheiro."}),
    (r"I am sending a check for (?P<a>K)\.", {
        "es": "Envío un cheque de {a}.", "zh": "我附上一张 {a} 的支票。", "vi": "Tôi gửi một tấm séc {a}.", "pt": "Estou enviando um cheque de {a}."}),
    (r"I will pay (?P<a>K) online\.", {
        "es": "Pagaré {a} por internet.", "zh": "我会在网上支付 {a}。", "vi": "Tôi sẽ trả {a} qua mạng.", "pt": "Vou pagar {a} pela internet."}),
    (r"Paying (?P<a>K) is hard for our family right now\. Is there financial help\?", {
        "es": "En este momento es difícil para nuestra familia pagar {a}. ¿Hay ayuda económica?", "zh": "我们家现在付 {a} 有困难。请问有经济补助吗？",
        "vi": "Lúc này gia đình chúng tôi khó trả {a}. Có hỗ trợ tài chính không?", "pt": "Neste momento é difícil para a nossa família pagar {a}. Existe ajuda financeira?"}),
    (r"I am the parent of (?P<n>.+?)\. I would like a (?P<l>\w+) interpreter for the meeting on (?P<d>K) at (?P<t>K)\.", {
        "es": "Soy madre, padre o tutor de {n}. Quiero un intérprete de {l} para la reunión del {d}, a las {t}.",
        "zh": "我是 {n} 的家长。请为 {d} {t} 的会议安排一位{l}翻译。",
        "vi": "Tôi là phụ huynh của {n}. Xin cho tôi một thông dịch viên {l} cho buổi họp vào {d}, lúc {t}.",
        "pt": "Sou mãe, pai ou responsável de {n}. Quero um intérprete de {l} para a reunião de {d}, às {t}."}),
    (r"I understand that this is provided at no cost\. Thank you for arranging it\.", {
        "es": "Entiendo que esto no tiene costo. Gracias por organizarlo.", "zh": "我知道这是免费提供的。谢谢你们安排。",
        "vi": "Tôi hiểu rằng việc này miễn phí. Cảm ơn nhà trường đã sắp xếp.", "pt": "Entendo que isso é gratuito. Obrigado por organizar."}),
    (r"(?P<n>.+?) has a medical appointment on (?P<d>K) at (?P<t>K)\. (?P<w>.+?) will pick (?P<f>\S+) up at (?P<u>K)\.", {
        "es": "{n} tiene una cita médica el {d}, a las {t}. {w} recogerá a {f} a las {u}.", "zh": "{n} 在 {d} {t} 要看医生。{w} 会在 {u} 来接 {f}。",
        "vi": "{n} có hẹn khám bệnh vào {d}, lúc {t}. {w} sẽ đón {f} lúc {u}.", "pt": "{n} tem uma consulta médica em {d}, às {t}. {w} vai buscar {f} às {u}."}),
    (r"Could you please send me the free and reduced-price meal application for (?P<n>.+?)\?", {
        "es": "¿Podrían enviarme la solicitud de comidas gratis o a precio reducido para {n}?", "zh": "请问可以把 {n} 的免费或减价餐申请表发给我吗？",
        "vi": "Xin gửi cho tôi đơn xin bữa ăn miễn phí hoặc giảm giá cho {n}.", "pt": "Poderiam me enviar o pedido de refeições grátis ou com desconto para {n}?"}),
    (r"Could we pay (?P<n>.+?)'s balance in smaller payments\?", {
        "es": "¿Podemos pagar el saldo de {n} en pagos más pequeños?", "zh": "请问 {n} 的欠费可以分几次付吗？",
        "vi": "Chúng tôi có thể trả số tiền còn thiếu của {n} thành nhiều lần nhỏ không?", "pt": "Podemos pagar o saldo de {n} em parcelas menores?"}),
    (r"Thank you for (?P<n>.+?)'s report\. I have some questions:", {
        "es": "Gracias por el informe de {n}. Tengo algunas preguntas:", "zh": "谢谢 {n} 的成绩单。我有几个问题：",
        "vi": "Cảm ơn thầy cô về phiếu điểm của {n}. Tôi có vài câu hỏi:", "pt": "Obrigado pelo boletim de {n}. Tenho algumas perguntas:"}),
    (r"I wrote to you on (?P<d>K) to ask for another conference time for (?P<n>.+?)\.", {
        "es": "Les escribí el {d} para pedir otra hora para la reunión de {n}.", "zh": "我在 {d} 写信，请求为 {n} 的家长会另外安排时间。",
        "vi": "Tôi đã viết thư vào {d} để xin một giờ họp khác cho {n}.", "pt": "Escrevi em {d} para pedir outro horário para a reunião de {n}."}),
    (r"I wrote to you on (?P<d>K) to ask for a conference time for (?P<n>.+?)\.", {
        "es": "Les escribí el {d} para pedir una hora para la reunión de {n}.", "zh": "我在 {d} 写信，请求为 {n} 安排家长会时间。",
        "vi": "Tôi đã viết thư vào {d} để xin giờ họp cho {n}.", "pt": "Escrevi em {d} para pedir um horário para a reunião de {n}."}),
    (r"I wrote to you on (?P<d>K) to ask for a (?P<l>\w+) interpreter for (?P<n>.+?)'s meeting\.", {
        "es": "Les escribí el {d} para pedir un intérprete de {l} para la reunión de {n}.", "zh": "我在 {d} 写信，请求为 {n} 的会议安排{l}翻译。",
        "vi": "Tôi đã viết thư vào {d} để xin thông dịch viên {l} cho buổi họp của {n}.", "pt": "Escrevi em {d} para pedir um intérprete de {l} para a reunião de {n}."}),
    (r"I wrote to you on (?P<d>K) to ask about help with costs for (?P<n>.+?)\.", {
        "es": "Les escribí el {d} para preguntar por ayuda con los costos de {n}.", "zh": "我在 {d} 写信，询问 {n} 的费用补助。",
        "vi": "Tôi đã viết thư vào {d} để hỏi về hỗ trợ chi phí cho {n}.", "pt": "Escrevi em {d} para perguntar sobre ajuda com os custos de {n}."}),
    (r"I wrote to you on (?P<d>K) with questions about (?P<n>.+?)'s report\.", {
        "es": "Les escribí el {d} con preguntas sobre el informe de {n}.", "zh": "我在 {d} 写信，问了几个关于 {n} 成绩单的问题。",
        "vi": "Tôi đã viết thư vào {d} để hỏi về phiếu điểm của {n}.", "pt": "Escrevi em {d} com perguntas sobre o boletim de {n}."}),
    (r"I have not received an answer yet\.", {
        "es": "Todavía no he recibido respuesta.", "zh": "我还没有收到回复。", "vi": "Tôi chưa nhận được trả lời.", "pt": "Ainda não recebi resposta."}),
    (r"The conferences are on (?P<d>K)\.", {
        "es": "Las reuniones son el {d}.", "zh": "家长会在 {d} 举行。", "vi": "Các buổi họp diễn ra vào {d}.", "pt": "As reuniões são em {d}."}),
    (r"The meeting is on (?P<d>K) at (?P<t>K)\.", {
        "es": "La reunión es el {d}, a las {t}.", "zh": "会议在 {d} {t}。", "vi": "Buổi họp vào {d}, lúc {t}.", "pt": "A reunião é em {d}, às {t}."}),
    (r"Could you please answer this week\?", {
        "es": "¿Podrían responder esta semana, por favor?", "zh": "请问这周可以回复吗？",
        "vi": "Xin nhà trường trả lời trong tuần này.", "pt": "Poderiam responder esta semana, por favor?"}),
]
P = [(re.compile(p.replace("K)", K + ")"), re.I if p.startswith("My answer") else 0), by) for p, by in P]
AND = {"es": " y ", "zh": "、", "vi": " và ", "pt": " e "}


def translate(masked, lang):
    """One masked English template line -> the same sentence in `lang`, placeholders kept. None when it is not a template line."""
    for pat, by in P:
        m = pat.fullmatch(masked.strip())
        if not m:
            continue
        g = {k: v or "" for k, v in m.groupdict().items()}
        if "g" in g:
            g["gr"] = GR[lang].format(g=g["g"])
        if "l" in g:
            code, own = OWN.get(g["l"], (None, None))
            if code != lang:
                return None  # another language than the reader's own: leave it to the AI
            g["l"] = own
        if "t" in g:
            g["t"] = g["t"].replace(" and ", AND[lang]).replace(", ", "、" if lang == "zh" else ", ")
        return by[lang].format(**g)
    return None
