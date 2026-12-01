// Hero search bar, on the Draft and Explore pages: filters the grid as you type.
// Enter clicks the first hero still shown, Escape clears the search.

// Same normalisation as the server: "Anti-Mage" -> "antimage".
function search_key(text) {
    return text.toLowerCase().replace(/[^a-z0-9]/g, "");
}

function filter_heroes() {
    const query = search_key($("#heroSearch").val());
    let shown = 0;

    $(".hero").each(function () {
        // data-search holds every name a player may type (old and new names).
        const match = $(this).attr("data-search").includes(query);
        $(this).toggleClass("hidden", !match);
        if (match) {
            shown++;
        }
    });

    $("#noMatch").toggleClass("hidden", shown > 0);
}

function clear_search() {
    $("#heroSearch").val("");
    filter_heroes();
}

$(document).ready(function () {
    const search = $("#heroSearch");

    search.on("input", filter_heroes);

    search.keydown(function (event) {
        if (event.key === "Escape") {
            clear_search();
        }

        if (event.key === "Enter" && search_key(search.val())) {
            $(".hero:not(.hidden):not(.used)").first().click();
            clear_search();
        }
    });
});
