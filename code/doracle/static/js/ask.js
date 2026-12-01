// Ask the Oracle one question. There is no follow-up: every Send is independent.
// Each question and its answer are shown as a card, newest first.

$(document).ready(function () {
    const askButton = $("#askBtn");
    const questionInput = $("#questionInput");
    const answers = $("#answers");

    function ask() {
        const question = questionInput.val().trim();
        if (!question) {
            questionInput.focus();
            return;
        }

        // .text() everywhere: the answer is shown as plain text, never as HTML.
        const card = $('<div class="answer"></div>');
        $('<div class="question"></div>').text(question).appendTo(card);
        const body = $('<div class="body thinking"></div>').text("The Oracle is thinking...");
        body.appendTo(card);
        answers.prepend(card);

        askButton.prop("disabled", true);
        questionInput.val("");

        $.ajax({
            type: "POST",
            url: "/api/ask",
            contentType: "application/json; charset=utf-8",
            data: JSON.stringify({
                "question": question,
                "radiant": draft.radiant,
                "dire": draft.dire,
                "radiant_bans": draft.radiant_bans,
                "dire_bans": draft.dire_bans
            }),
            dataType: "json"
        })
            .done(function (data) {
                body.removeClass("thinking").text(data.answer);
            })
            .fail(function (xhr) {
                const error = (xhr.responseJSON || {}).error || xhr.statusText;
                body.removeClass("thinking").addClass("error").text("Error: " + error);
            })
            .always(function () {
                askButton.prop("disabled", false);
            });
    }

    askButton.click(ask);

    // Ctrl/Cmd+Enter also sends.
    questionInput.keydown(function (event) {
        if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
            ask();
        }
    });

    // Example questions: one click asks them.
    $(".example").click(function () {
        questionInput.val($(this).text().trim());
        ask();
    });
});
