// The draft currently on screen. ask.js sends this along with every question.
const draft = {
    radiant: [],
    dire: [],
    radiant_bans: [],
    dire_bans: [],
};

const LIMITS = { radiant: 5, dire: 5, radiant_bans: 7, dire_bans: 7 };

// The pool a clicked hero goes to: one of the draft keys above.
let target = "radiant";

// Counts prediction requests, so a slow old answer never overwrites a newer one.
let prediction_request = 0;

$(document).ready(function () {
    // Choose where the next hero goes.
    $(".target").click(function () {
        target = $(this).data("target");
        $(".target").removeClass("active");
        $(this).addClass("active");
        $("#heroSearch").focus();
    });

    // Click a hero (or press Enter in the search bar) to add it.
    $(".hero").click(function () {
        add_hero($(this).data("heroid"));
    });

    // Click a filled slot to clear it again.
    $(".slot").click(function () {
        const hero_id = $(this).data("heroid");
        if (hero_id !== undefined) {
            remove_hero(draft[$(this).data("pool")], hero_id);
        }
    });
});

function percent(probability) {
    return (100 * probability).toFixed(1) + "%";
}

// Win prediction of the trained model (/suggest1), shown as a Radiant/Dire bar.
function predict() {
    const request = ++prediction_request;

    if (draft.radiant.length + draft.dire.length === 0) {
        $("#predictionBar").addClass("hidden");
        $("#predictionHint").removeClass("hidden");
        return;
    }

    $.ajax({
        type: "POST",
        url: "/suggest1",
        contentType: "application/json; charset=utf-8",
        data: JSON.stringify({ radiant: draft.radiant, dire: draft.dire }),
        dataType: "json",
    }).done(function (data) {
        if (request !== prediction_request) {
            return;
        }
        const radiant = data.radiant_win_probability;
        $("#radiantPct").text("Radiant " + percent(radiant));
        $("#direPct").text(percent(1 - radiant) + " Dire");
        $("#radiantBar").css("width", (100 * radiant) + "%");
        $("#predictionHint").addClass("hidden");
        $("#predictionBar").removeClass("hidden");
    });
}

function is_used(hero_id) {
    return Object.values(draft).some(pool => pool.includes(hero_id));
}

function add_hero(hero_id) {
    const pool = draft[target];
    if (!is_used(hero_id) && pool.length < LIMITS[target]) {
        pool.push(hero_id);
        sync();
    }
}

function remove_hero(pool, hero_id) {
    const index = pool.indexOf(hero_id);
    if (index > -1) {
        pool.splice(index, 1);
        sync();
    }
}

// Redraw the slots, fade the heroes already used, refresh the win prediction.
function sync() {
    for (const [name, pool] of Object.entries(draft)) {
        $(`.slot[data-pool="${name}"]`).each(function (i) {
            const hero_id = pool[i];
            const slot = $(this);

            if (hero_id === undefined) {
                slot.empty().removeClass("filled").removeData("heroid").removeAttr("title");
                return;
            }

            const hero_name = $(`.hero[data-heroid="${hero_id}"]`).attr("title");
            slot.html(`<img src="/static/img/avatar-sb/${hero_id}.png" alt="">`)
                .addClass("filled")
                .data("heroid", hero_id)
                .attr("title", hero_name + " (click to remove)");
        });
    }

    $(".hero").each(function () {
        $(this).toggleClass("used", is_used($(this).data("heroid")));
    });

    predict();
}
