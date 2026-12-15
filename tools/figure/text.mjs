export const TEXT = {
  ru: {
    title: "Как работа доходит до «готово»",
    hint: "Наведи, чтобы вести заказ по линии",
    label: "Проверочная линия на верстаке. Короб заказа едет по ленте мимо штампа требований, стенда с циферблатом, ворот и закрытой будки приемки в лоток готового.",
    keys: [
      { mark: "lit", label: "Короб заказа, то, что строится по твоей просьбе" },
      { mark: "raised", label: "1 просьба, 2 штамп требований, 3 исполнитель, 4 стенд проверки и ворота, 5 приемка вслепую, 6 готово" },
      { mark: "flat", label: "Сзади слева тормоз «стоп» и катушка снимков «верни как было»" },
    ],
    caption: "Твоя просьба стоит карточкой у начала линии (1). Штамп ставит на короб ярлык с номерами требований (2), исполнитель собирает (3). Стенд опускает щуп, и ворота поднимаются, только когда стрелка на нуле, то есть проверки прошли (4). Если нет, короб едет назад к исполнителю. В закрытой будке приемщик видит лишь бланк просьбы в щели на крыше и сверяет с ним короб (5). Лампа загорается, короб уходит в лоток готового (6).",
    say: { idle: "просьба записана дословно", toStamp: "к штампу требований", stamp: "ярлык R01 R02 R03 R04", toBuild: "к исполнителю", build: "исполнитель строит", toGauge: "к стенду проверки", red: "код 3, ворота закрыты", back: "назад в работу", rework: "исполнитель чинит", green: "код 0, ворота открыты", toBooth: "в будку приемки", accept: "сверено с просьбой вслепую", toTray: "в лоток готового", done: "готово, адрес в отчете" },
  },
  en: {
    title: "How work reaches “done”",
    hint: "Hover to move the order along the line",
    label: "An inspection line on a bench. An order box rides a belt past a requirements stamp, a dial test stand, a gate and a closed acceptance booth into the done tray.",
    keys: [
      { mark: "lit", label: "The order box, what is being built from your request" },
      { mark: "raised", label: "1 request, 2 requirements stamp, 3 builder, 4 test stand and gate, 5 blind acceptance, 6 done" },
      { mark: "flat", label: "Back left, the stop brake and the snapshot reel for put it back" },
    ],
    caption: "Your request stands as a card at the start of the line (1). The stamp puts a label with numbered requirements on the box (2), and the builder assembles it (3). The stand lowers its probe, and the gate lifts only when the needle reads zero, which means the checks passed (4). If not, the box rides back to the builder. In the closed booth the reviewer sees only the request slip in the roof slot and checks the box against it (5). The lamp lights and the box goes to the done tray (6).",
    say: { idle: "request written down verbatim", toStamp: "to the requirements stamp", stamp: "label R01 R02 R03 R04", toBuild: "to the builder", build: "the builder is at work", toGauge: "to the test stand", red: "exit code 3, gate shut", back: "back to work", rework: "the builder fixes it", green: "exit code 0, gate open", toBooth: "into the acceptance booth", accept: "matched to the request, blind", toTray: "to the done tray", done: "done, address in the report" },
  },
};
TEXT.zh = { ...TEXT.en,
  title: "工作如何走到“完成”", hint: "移动鼠标，推动订单沿生产线前进",
  keys: [
    { mark: "lit", label: "订单箱，即按你的请求正在构建的东西" },
    { mark: "raised", label: "1 请求，2 需求印章，3 执行者，4 检测台与闸门，5 盲审验收，6 完成" },
    { mark: "flat", label: "左后方是“停”刹车和“恢复原样”的快照卷盘" },
  ],
  caption: "你的请求以卡片形式立在生产线起点。印章在箱子上贴上带编号的需求标签。执行者进行组装。检测台放下探针，只有指针归零、也就是检查通过时，闸门才会升起，否则箱子退回执行者。在封闭的验收亭里，验收者只能看到屋顶缝隙中的请求单，并据此核对箱子。灯亮起，箱子进入完成托盘。",
  say: { idle: "请求已逐字记录", toStamp: "前往需求印章", stamp: "标签 R01 R02 R03 R04", toBuild: "前往执行者", build: "执行者正在构建", toGauge: "前往检测台", red: "退出码 3，闸门关闭", back: "退回返工", rework: "执行者正在修复", green: "退出码 0，闸门打开", toBooth: "进入验收亭", accept: "已盲审核对请求", toTray: "进入完成托盘", done: "完成，地址在报告中" },
};
TEXT.es = { ...TEXT.en,
  title: "Cómo llega el trabajo a «listo»", hint: "Pasa el ratón para mover el pedido por la línea",
  keys: [
    { mark: "lit", label: "La caja del pedido, lo que se construye a partir de tu petición" },
    { mark: "raised", label: "1 petición, 2 sello de requisitos, 3 constructor, 4 banco de pruebas y compuerta, 5 aceptación a ciegas, 6 listo" },
    { mark: "flat", label: "Atrás a la izquierda, el freno «para» y el carrete de instantáneas" },
  ],
  caption: "Tu petición está como una tarjeta al inicio de la línea. El sello pone en la caja una etiqueta con los requisitos numerados. El constructor la arma. El banco baja la sonda y la compuerta sube solo cuando la aguja marca cero, es decir, cuando las comprobaciones pasan. Si no, la caja vuelve al constructor. En la cabina cerrada el revisor solo ve la hoja de la petición en la ranura del techo y compara la caja con ella. Se enciende la lámpara y la caja va a la bandeja de terminados.",
  say: { idle: "petición anotada palabra por palabra", toStamp: "al sello de requisitos", stamp: "etiqueta R01 R02 R03 R04", toBuild: "al constructor", build: "el constructor trabaja", toGauge: "al banco de pruebas", red: "código 3, compuerta cerrada", back: "de vuelta al trabajo", rework: "el constructor lo arregla", green: "código 0, compuerta abierta", toBooth: "a la cabina de aceptación", accept: "comparado a ciegas con la petición", toTray: "a la bandeja de terminados", done: "listo, dirección en el informe" },
};
