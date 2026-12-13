/**
 * FireIcon.jsx — Llama "clay" (plastilina) con capas, brillo y chispas
 * sueltas, usada en la página de producto para la prenda que se está
 * vendiendo. El SVG lo mandó el usuario; aquí solo están los atributos
 * pasados a camelCase para JSX.
 */
export default function FireIcon() {
  return (
    <svg viewBox="0 0 1000 1000" aria-hidden="true">
      <defs>
        <linearGradient id="fire-outer" x1="0.08" y1="0.55" x2="0.96" y2="0.48">
          <stop offset="0" stopColor="#ffb51d" />
          <stop offset="0.28" stopColor="#ff8a08" />
          <stop offset="0.62" stopColor="#ff5a08" />
          <stop offset="1" stopColor="#f13b12" />
        </linearGradient>
        <linearGradient id="fire-middle" x1="0.1" y1="0.15" x2="0.85" y2="0.9">
          <stop offset="0" stopColor="#fff13a" />
          <stop offset="0.35" stopColor="#ffbd13" />
          <stop offset="0.72" stopColor="#ff8508" />
          <stop offset="1" stopColor="#f65a08" />
        </linearGradient>
        <linearGradient id="fire-inner" x1="0.15" y1="0.05" x2="0.8" y2="0.95">
          <stop offset="0" stopColor="#fff94b" />
          <stop offset="0.42" stopColor="#ffdf16" />
          <stop offset="1" stopColor="#ffad08" />
        </linearGradient>
        <linearGradient id="fire-spark" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#ffe72a" />
          <stop offset="0.55" stopColor="#ff9d08" />
          <stop offset="1" stopColor="#f45a08" />
        </linearGradient>
        <radialGradient id="fire-left-glow" cx="38%" cy="61%" r="58%">
          <stop offset="0" stopColor="#fff66a" stopOpacity=".95" />
          <stop offset=".38" stopColor="#ffd32a" stopOpacity=".52" />
          <stop offset="1" stopColor="#ff9a08" stopOpacity="0" />
        </radialGradient>
        <radialGradient id="fire-shine" cx="30%" cy="18%" r="75%">
          <stop offset="0" stopColor="#fff9a0" stopOpacity=".9" />
          <stop offset=".28" stopColor="#fff26a" stopOpacity=".28" />
          <stop offset="1" stopColor="#fff26a" stopOpacity="0" />
        </radialGradient>
        <filter id="fire-soft-shadow" x="-30%" y="-30%" width="160%" height="170%">
          <feGaussianBlur in="SourceAlpha" stdDeviation="13" result="blur" />
          <feOffset dy="12" dx="3" result="offset" />
          <feComponentTransfer><feFuncA type="linear" slope=".23" /></feComponentTransfer>
          <feMerge><feMergeNode /><feMergeNode in="SourceGraphic" /></feMerge>
        </filter>
        <filter id="fire-glow" x="-50%" y="-50%" width="200%" height="200%">
          <feGaussianBlur stdDeviation="7" />
        </filter>
      </defs>

      <g filter="url(#fire-soft-shadow)">
        <path d="M615 45 C638 56 671 91 679 125 C685 151 679 174 668 190 C659 203 648 193 641 178 C632 159 620 150 604 145 C590 139 585 126 590 109 C596 91 606 70 615 45Z" fill="url(#fire-spark)" />
        <path d="M270 286 C280 300 296 319 300 339 C304 359 294 379 278 389 C266 397 257 386 255 370 C252 349 253 324 261 305Z" fill="url(#fire-spark)" />
        <path d="M825 410 C838 425 852 447 851 465 C850 482 838 491 826 484 C814 477 810 462 803 448 C795 431 807 414 825 410Z" fill="url(#fire-spark)" />
        <path d="M820 604 C841 618 857 651 855 679 C853 704 840 726 826 727 C810 728 807 702 804 680 C800 649 801 620 820 604Z" fill="url(#fire-spark)" />
      </g>

      <g filter="url(#fire-soft-shadow)">
        <path d="M371 111 C431 119 528 164 603 222 C671 274 724 338 750 414 C763 451 765 485 773 503 C789 477 796 449 811 438 C837 463 856 518 865 574 C883 686 864 791 813 865 C757 948 661 979 548 982 C422 985 310 947 244 871 C190 808 174 724 192 639 C205 576 242 515 284 456 C326 397 368 348 386 289 C401 241 384 195 371 161 C364 142 359 125 371 111Z" fill="url(#fire-outer)" />
        <path d="M371 111 C431 119 528 164 603 222 C671 274 724 338 750 414 C763 451 765 485 773 503 C789 477 796 449 811 438 C837 463 856 518 865 574 C883 686 864 791 813 865 C757 948 661 979 548 982 C422 985 310 947 244 871 C190 808 174 724 192 639 C205 576 242 515 284 456 C326 397 368 348 386 289 C401 241 384 195 371 161 C364 142 359 125 371 111Z" fill="url(#fire-left-glow)" />
        <path d="M391 132 C457 158 543 209 611 273 C679 337 723 405 738 478" fill="none" stroke="#ffd34b" strokeWidth="13" strokeLinecap="round" opacity=".28" filter="url(#fire-glow)" />
        <path d="M379 127 C406 138 437 153 465 173" fill="none" stroke="#fff3a0" strokeWidth="8" strokeLinecap="round" opacity=".38" />
      </g>

      <path d="M275 856 C236 814 218 753 229 688 C237 638 260 590 291 555 C290 602 310 621 326 596 C342 566 342 531 367 497 C373 575 403 626 439 678 C473 730 476 794 447 847 C417 902 330 908 275 856Z" fill="#ff9b0a" opacity=".9" />
      <path d="M687 894 C741 853 776 789 778 718 C779 672 770 634 753 594 C749 648 726 669 711 638 C697 610 701 575 681 540 C662 600 632 650 606 694 C574 748 574 819 610 865 C630 891 657 903 687 894Z" fill="#ff6508" opacity=".9" />

      <path d="M416 930 C368 889 350 825 367 759 C381 704 422 653 457 606 C484 569 500 527 510 470 C531 510 545 551 565 586 C590 631 627 669 652 715 C684 775 682 849 643 899 C595 961 476 976 416 930Z" fill="url(#fire-middle)" />
      <path d="M416 930 C368 889 350 825 367 759 C381 704 422 653 457 606 C484 569 500 527 510 470 C531 510 545 551 565 586 C590 631 627 669 652 715 C684 775 682 849 643 899 C595 961 476 976 416 930Z" fill="url(#fire-shine)" opacity=".7" />

      <path d="M435 940 C410 915 401 878 412 843 C424 806 458 780 470 742 C481 709 477 681 493 649 C506 680 529 704 548 733 C575 775 605 810 612 851 C620 900 591 944 548 960 C507 976 463 967 435 940Z" fill="url(#fire-inner)" />
      <path d="M437 933 C423 905 425 875 440 848 C450 830 465 816 474 797" fill="none" stroke="#fffca0" strokeWidth="11" strokeLinecap="round" opacity=".58" />

      <path d="M223 685 C226 604 265 531 315 468" fill="none" stroke="#ffe17a" strokeWidth="10" strokeLinecap="round" opacity=".2" />
      <path d="M744 514 C766 579 775 652 765 714" fill="none" stroke="#ffb24c" strokeWidth="9" strokeLinecap="round" opacity=".2" />
    </svg>
  )
}
